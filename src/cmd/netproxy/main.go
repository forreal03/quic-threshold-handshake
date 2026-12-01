// Command netproxy relays UDP packets, or TCP bytes, between two processes on
// one host and delays or drops them on the way. It stands in for tc netem
// where a measurement cannot use network namespaces or Docker.
//
// A route has a listen address and a target address. The client of the route
// sends to the listen address. The proxy gives every client address its own
// socket towards the target, so the target sees one peer per client and the
// proxy knows where to send each answer. Packet boundaries are kept.
//
// The forward direction runs from the client to the target and the reverse
// direction from the target to the client. Each direction has its own delay
// and loss. A round trip R is set as R/2 in each direction, as with netem.
// Every packet gets its release time when it arrives: arrival time plus the
// delay. A scheduler sends it at that time.
//
// TCP routes only delay. They carry bytes, not packets, and the kernel
// retransmits what the proxy would drop, so a loss rate other than zero is
// refused. The proxy adds one round trip before the first bytes of a
// connection, because the client's connect call returns at once and the
// handshake of a real path would take that long.
//
// With -control the proxy reads commands from standard input. A line of
// "set key=value ..." changes the settings of every route while it runs. The
// keys are fwd-delay-ms, rev-delay-ms, fwd-loss and rev-loss.
//
// On SIGINT or SIGTERM the proxy writes the packet counts of every route as
// JSON to -stats and exits.
package main

import (
	"bufio"
	"container/heap"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"math/rand/v2"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

// settings are the link parameters of one proxy. Delays are in milliseconds
// and losses in percent.
type settings struct {
	FwdDelayMs float64 `json:"fwd_delay_ms"`
	RevDelayMs float64 `json:"rev_delay_ms"`
	FwdLoss    float64 `json:"fwd_loss_pct"`
	RevLoss    float64 `json:"rev_loss_pct"`
}

func (s settings) delay(forward bool) time.Duration {
	ms := s.RevDelayMs
	if forward {
		ms = s.FwdDelayMs
	}
	return time.Duration(ms * float64(time.Millisecond))
}

func (s settings) loss(forward bool) float64 {
	if forward {
		return s.FwdLoss
	}
	return s.RevLoss
}

func (s settings) validate() error {
	for name, v := range map[string]float64{"fwd-delay-ms": s.FwdDelayMs, "rev-delay-ms": s.RevDelayMs} {
		if v < 0 {
			return fmt.Errorf("%s must not be negative", name)
		}
	}
	for name, v := range map[string]float64{"fwd-loss": s.FwdLoss, "rev-loss": s.RevLoss} {
		if v < 0 || v > 100 {
			return fmt.Errorf("%s must be between 0 and 100", name)
		}
	}
	return nil
}

// counters count the packets of one direction of one route.
type counters struct {
	received  atomic.Int64
	delivered atomic.Int64
	dropped   atomic.Int64
	bytes     atomic.Int64
}

func (c *counters) snapshot() map[string]int64 {
	return map[string]int64{
		"received": c.received.Load(), "delivered": c.delivered.Load(),
		"dropped": c.dropped.Load(), "bytes": c.bytes.Load(),
	}
}

// proxy holds what every route shares: the settings, the random source of the
// loss decisions and the clock.
type proxy struct {
	cur  atomic.Pointer[settings]
	mu   sync.Mutex
	rng  *rand.Rand
	idle time.Duration
	// lossAllowed is false when a TCP route exists, which cannot lose packets.
	hasTCP bool
}

func newProxy(s settings, seed uint64, idle time.Duration) *proxy {
	p := &proxy{rng: rand.New(rand.NewPCG(seed, seed^0x9e3779b97f4a7c15)), idle: idle}
	p.cur.Store(&s)
	return p
}

func (p *proxy) set(s settings) error {
	if err := s.validate(); err != nil {
		return err
	}
	if p.hasTCP && (s.FwdLoss > 0 || s.RevLoss > 0) {
		return errors.New("a TCP route cannot lose packets")
	}
	p.cur.Store(&s)
	return nil
}

// drops decides, for one arriving packet, whether the direction loses it.
func (p *proxy) drops(forward bool) bool {
	loss := p.cur.Load().loss(forward)
	if loss <= 0 {
		return false
	}
	p.mu.Lock()
	v := p.rng.Float64() * 100
	p.mu.Unlock()
	return v < loss
}

// sleepUntil waits until t. Go rounds the timeouts of its timers up to whole
// milliseconds when no other goroutine is runnable, which would delay every
// packet by up to a millisecond. The wait therefore ends with a nanosleep, which has a
// resolution of about 50 microseconds.
func sleepUntil(t time.Time) {
	for {
		d := time.Until(t)
		switch {
		case d <= 0:
			return
		case d > coarseLimit:
			time.Sleep(d - coarseMargin)
		default:
			ts := syscall.NsecToTimespec(int64(d))
			_ = syscall.Nanosleep(&ts, nil)
		}
	}
}

const (
	coarseLimit  = 3 * time.Millisecond
	coarseMargin = 2 * time.Millisecond
)

// item is one packet waiting for its release time.
type item struct {
	at   time.Time
	seq  uint64
	data []byte
	send func([]byte) error
	cnt  *counters
}

type itemHeap []*item

func (h itemHeap) Len() int { return len(h) }
func (h itemHeap) Less(i, j int) bool {
	if h[i].at.Equal(h[j].at) {
		return h[i].seq < h[j].seq
	}
	return h[i].at.Before(h[j].at)
}
func (h itemHeap) Swap(i, j int) { h[i], h[j] = h[j], h[i] }
func (h *itemHeap) Push(x any)   { *h = append(*h, x.(*item)) }
func (h *itemHeap) Pop() any {
	old := *h
	n := len(old)
	it := old[n-1]
	old[n-1] = nil
	*h = old[:n-1]
	return it
}

// scheduler sends packets at their release times, earliest first.
type scheduler struct {
	mu     sync.Mutex
	h      itemHeap
	seq    uint64
	wake   chan struct{}
	done   chan struct{}
	exited chan struct{}
}

func newScheduler() *scheduler {
	s := &scheduler{wake: make(chan struct{}, 1), done: make(chan struct{}), exited: make(chan struct{})}
	go s.run()
	return s
}

func (s *scheduler) add(it *item) {
	s.mu.Lock()
	s.seq++
	it.seq = s.seq
	first := len(s.h) == 0 || it.at.Before(s.h[0].at)
	heap.Push(&s.h, it)
	s.mu.Unlock()
	if first {
		select {
		case s.wake <- struct{}{}:
		default:
		}
	}
}

func (s *scheduler) pending() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return len(s.h)
}

func (s *scheduler) run() {
	defer close(s.exited)
	runtime.LockOSThread()
	timer := time.NewTimer(time.Hour)
	defer timer.Stop()
	for {
		select {
		case <-s.done:
			return
		default:
		}
		wait := time.Duration(-1)
		s.mu.Lock()
		for len(s.h) > 0 {
			now := time.Now()
			if top := s.h[0]; top.at.After(now) {
				wait = top.at.Sub(now)
				break
			}
			it := heap.Pop(&s.h).(*item)
			s.mu.Unlock()
			if err := it.send(it.data); err == nil {
				it.cnt.delivered.Add(1)
				it.cnt.bytes.Add(int64(len(it.data)))
			}
			s.mu.Lock()
		}
		s.mu.Unlock()
		switch {
		case wait < 0:
			// Nothing is waiting.
			select {
			case <-s.wake:
			case <-s.done:
				return
			}
		case wait > coarseLimit:
			// Wake early enough for the exact wait below; a packet with an earlier release wakes it sooner.
			timer.Reset(wait - coarseMargin)
			select {
			case <-timer.C:
			case <-s.wake:
			case <-s.done:
				return
			}
		default:
			ts := syscall.NsecToTimespec(int64(wait))
			_ = syscall.Nanosleep(&ts, nil)
		}
	}
}

func (s *scheduler) stop() {
	close(s.done)
	<-s.exited
}

// udpSession is the state of one client address of a UDP route.
type udpSession struct {
	client   netip.AddrPort
	upstream *net.UDPConn
	last     atomic.Int64 // unix nanoseconds of the latest packet in either direction
}

type udpRoute struct {
	p       *proxy
	listen  string
	target  string
	conn    *net.UDPConn
	targetA *net.UDPAddr
	fwd     *scheduler
	rev     *scheduler
	fwdCnt  counters
	revCnt  counters

	mu       sync.Mutex
	sessions map[netip.AddrPort]*udpSession
	total    int
	closed   bool
	wg       sync.WaitGroup
	quit     chan struct{}
}

func (p *proxy) startUDP(listen, target string) (*udpRoute, error) {
	la, err := net.ResolveUDPAddr("udp", listen)
	if err != nil {
		return nil, err
	}
	ta, err := net.ResolveUDPAddr("udp", target)
	if err != nil {
		return nil, err
	}
	conn, err := net.ListenUDP("udp", la)
	if err != nil {
		return nil, err
	}
	_ = conn.SetReadBuffer(8 << 20)
	_ = conn.SetWriteBuffer(8 << 20)
	r := &udpRoute{
		p: p, listen: conn.LocalAddr().String(), target: target, conn: conn, targetA: ta,
		fwd: newScheduler(), rev: newScheduler(), sessions: map[netip.AddrPort]*udpSession{}, quit: make(chan struct{}),
	}
	r.wg.Add(2)
	go r.readClients()
	go r.janitor()
	return r, nil
}

func (r *udpRoute) readClients() {
	defer r.wg.Done()
	buf := make([]byte, 65536)
	for {
		n, from, err := r.conn.ReadFromUDPAddrPort(buf)
		now := time.Now()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return
			}
			continue
		}
		r.fwdCnt.received.Add(1)
		if r.p.drops(true) {
			r.fwdCnt.dropped.Add(1)
			continue
		}
		from = netip.AddrPortFrom(from.Addr().Unmap(), from.Port())
		s := r.session(from)
		if s == nil {
			return
		}
		s.last.Store(now.UnixNano())
		data := append([]byte(nil), buf[:n]...)
		r.fwd.add(&item{
			at: now.Add(r.p.cur.Load().delay(true)), data: data, cnt: &r.fwdCnt,
			send: func(b []byte) error { _, err := s.upstream.Write(b); return err },
		})
	}
}

// session returns the session of a client address and creates it on the
// first packet. It returns nil when the route is closed.
func (r *udpRoute) session(client netip.AddrPort) *udpSession {
	r.mu.Lock()
	defer r.mu.Unlock()
	if r.closed {
		return nil
	}
	if s, ok := r.sessions[client]; ok {
		return s
	}
	up, err := net.DialUDP("udp", nil, r.targetA)
	if err != nil {
		log.Printf("route %s: dial %s: %v", r.listen, r.target, err)
		// A dead session object keeps the caller going; its packets are lost.
		return &udpSession{client: client, upstream: &net.UDPConn{}}
	}
	_ = up.SetReadBuffer(8 << 20)
	s := &udpSession{client: client, upstream: up}
	r.sessions[client] = s
	r.total++
	r.wg.Add(1)
	go r.readTarget(s)
	return s
}

func (r *udpRoute) readTarget(s *udpSession) {
	defer r.wg.Done()
	buf := make([]byte, 65536)
	for {
		n, err := s.upstream.Read(buf)
		now := time.Now()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return
			}
			// ECONNREFUSED after an ICMP port unreachable: the target is not up yet.
			continue
		}
		r.revCnt.received.Add(1)
		if r.p.drops(false) {
			r.revCnt.dropped.Add(1)
			continue
		}
		s.last.Store(now.UnixNano())
		data := append([]byte(nil), buf[:n]...)
		r.rev.add(&item{
			at: now.Add(r.p.cur.Load().delay(false)), data: data, cnt: &r.revCnt,
			send: func(b []byte) error { _, err := r.conn.WriteToUDPAddrPort(b, s.client); return err },
		})
	}
}

// janitor closes the sessions that have been silent for longer than the idle time.
func (r *udpRoute) janitor() {
	defer r.wg.Done()
	if r.p.idle <= 0 {
		return
	}
	tick := time.NewTicker(r.p.idle / 4)
	defer tick.Stop()
	for {
		select {
		case <-tick.C:
		case <-r.quit:
			return
		}
		r.mu.Lock()
		if r.closed {
			r.mu.Unlock()
			return
		}
		cutoff := time.Now().Add(-r.p.idle).UnixNano()
		for addr, s := range r.sessions {
			if s.last.Load() < cutoff && r.fwd.pending()+r.rev.pending() == 0 {
				_ = s.upstream.Close()
				delete(r.sessions, addr)
			}
		}
		r.mu.Unlock()
	}
}

func (r *udpRoute) close() {
	r.mu.Lock()
	r.closed = true
	close(r.quit)
	_ = r.conn.Close()
	for _, s := range r.sessions {
		_ = s.upstream.Close()
	}
	r.mu.Unlock()
	r.wg.Wait()
	r.fwd.stop()
	r.rev.stop()
}

func (r *udpRoute) stats() map[string]any {
	r.mu.Lock()
	active, total := len(r.sessions), r.total
	r.mu.Unlock()
	return map[string]any{
		"proto": "udp", "listen": r.listen, "target": r.target,
		"forward": r.fwdCnt.snapshot(), "reverse": r.revCnt.snapshot(),
		"sessions_total": total, "sessions_open": active,
		"pending_at_exit": r.fwd.pending() + r.rev.pending(),
	}
}

// tcpRoute delays the bytes of TCP connections.
type tcpRoute struct {
	p      *proxy
	listen string
	target string
	ln     net.Listener
	fwdCnt counters
	revCnt counters
	conns  atomic.Int64
	wg     sync.WaitGroup
}

func (p *proxy) startTCP(listen, target string) (*tcpRoute, error) {
	ln, err := net.Listen("tcp", listen)
	if err != nil {
		return nil, err
	}
	r := &tcpRoute{p: p, listen: ln.Addr().String(), target: target, ln: ln}
	r.wg.Add(1)
	go r.accept()
	return r, nil
}

func (r *tcpRoute) accept() {
	defer r.wg.Done()
	for {
		c, err := r.ln.Accept()
		if err != nil {
			return
		}
		r.conns.Add(1)
		r.wg.Add(1)
		go r.serve(c)
	}
}

// chunk is bytes read from one side of a TCP connection; a nil slice marks end of stream.
type chunk struct {
	at   time.Time
	data []byte
}

func (r *tcpRoute) serve(client net.Conn) {
	defer r.wg.Done()
	defer client.Close()
	// The client's connect returned at once. The first bytes leave after the
	// round trip that a real handshake would have taken.
	opened := time.Now()
	s := r.p.cur.Load()
	handshake := s.delay(true) + s.delay(false)
	target, err := net.Dial("tcp", r.target)
	if err != nil {
		log.Printf("route %s: dial %s: %v", r.listen, r.target, err)
		return
	}
	defer target.Close()
	for _, c := range []net.Conn{client, target} {
		if tc, ok := c.(*net.TCPConn); ok {
			_ = tc.SetNoDelay(true)
		}
	}
	var done sync.WaitGroup
	done.Add(2)
	go func() { defer done.Done(); r.pump(client, target, true, &r.fwdCnt, opened.Add(handshake)) }()
	go func() { defer done.Done(); r.pump(target, client, false, &r.revCnt, time.Time{}) }()
	done.Wait()
}

// pump copies from src to dst. Reading and writing run in separate goroutines
// joined by a queue, so that a slow write does not delay the timestamps.
func (r *tcpRoute) pump(src, dst net.Conn, forward bool, cnt *counters, notBefore time.Time) {
	queue := make(chan chunk, 4096)
	finished := make(chan struct{})
	go func() {
		defer close(finished)
		for ck := range queue {
			sleepUntil(ck.at)
			if ck.data == nil {
				if tc, ok := dst.(*net.TCPConn); ok {
					_ = tc.CloseWrite()
				}
				return
			}
			if _, err := dst.Write(ck.data); err != nil {
				_ = src.Close()
				return
			}
			cnt.delivered.Add(1)
			cnt.bytes.Add(int64(len(ck.data)))
		}
	}()
	last := notBefore
	buf := make([]byte, 65536)
	for {
		n, err := src.Read(buf)
		now := time.Now()
		if n > 0 {
			cnt.received.Add(1)
			// Bytes cannot leave before the handshake of a real path would have ended.
			sent := now
			if sent.Before(notBefore) {
				sent = notBefore
			}
			at := sent.Add(r.p.cur.Load().delay(forward))
			if at.Before(last) {
				at = last
			}
			last = at
			select {
			case queue <- chunk{at: at, data: append([]byte(nil), buf[:n]...)}:
			case <-finished:
				return
			}
		}
		if err != nil {
			at := now.Add(r.p.cur.Load().delay(forward))
			if at.Before(last) {
				at = last
			}
			select {
			case queue <- chunk{at: at}:
			case <-finished:
			}
			close(queue)
			<-finished
			return
		}
	}
}

func (r *tcpRoute) close() {
	_ = r.ln.Close()
}

func (r *tcpRoute) stats() map[string]any {
	return map[string]any{
		"proto": "tcp", "listen": r.listen, "target": r.target,
		"forward": r.fwdCnt.snapshot(), "reverse": r.revCnt.snapshot(),
		"connections_total": r.conns.Load(),
	}
}

type route interface {
	close()
	stats() map[string]any
}

type multiFlag []string

func (m *multiFlag) String() string     { return strings.Join(*m, ",") }
func (m *multiFlag) Set(v string) error { *m = append(*m, v); return nil }

func splitRoute(spec string) (string, string, error) {
	listen, target, ok := strings.Cut(spec, "=")
	if !ok || listen == "" || target == "" {
		return "", "", fmt.Errorf("route %q must look like LISTEN=TARGET", spec)
	}
	return listen, target, nil
}

// applyCommand changes the settings from one "set key=value ..." line.
func (p *proxy) applyCommand(line string) error {
	fields := strings.Fields(line)
	if len(fields) == 0 || fields[0] != "set" {
		return fmt.Errorf("unknown command %q", line)
	}
	s := *p.cur.Load()
	for _, kv := range fields[1:] {
		key, val, ok := strings.Cut(kv, "=")
		if !ok {
			return fmt.Errorf("%q is not key=value", kv)
		}
		v, err := strconv.ParseFloat(val, 64)
		if err != nil {
			return fmt.Errorf("%s: %w", key, err)
		}
		switch key {
		case "fwd-delay-ms":
			s.FwdDelayMs = v
		case "rev-delay-ms":
			s.RevDelayMs = v
		case "fwd-loss":
			s.FwdLoss = v
		case "rev-loss":
			s.RevLoss = v
		default:
			return fmt.Errorf("unknown key %q", key)
		}
	}
	return p.set(s)
}

func main() {
	var udps, tcps multiFlag
	flag.Var(&udps, "udp", "UDP route LISTEN=TARGET; repeatable")
	flag.Var(&tcps, "tcp", "TCP route LISTEN=TARGET; repeatable")
	rtt := flag.Float64("rtt-ms", 0, "round-trip delay in ms; sets both directions to half, before the explicit flags")
	loss := flag.Float64("loss", 0, "loss in percent of both directions, before the explicit flags")
	fwdDelay := flag.Float64("fwd-delay-ms", -1, "delay of the direction from the client to the target in ms")
	revDelay := flag.Float64("rev-delay-ms", -1, "delay of the direction from the target to the client in ms")
	fwdLoss := flag.Float64("fwd-loss", -1, "loss of the direction from the client to the target in percent")
	revLoss := flag.Float64("rev-loss", -1, "loss of the direction from the target to the client in percent")
	seed := flag.Uint64("seed", 1, "seed of the loss decisions")
	idle := flag.Duration("idle", 60*time.Second, "time after which a silent UDP client address is forgotten; 0 keeps it")
	statsPath := flag.String("stats", "", "JSON file for the packet counts, written on exit")
	control := flag.Bool("control", false, "read settings commands from standard input")
	flag.Parse()

	s := settings{FwdDelayMs: *rtt / 2, RevDelayMs: *rtt / 2, FwdLoss: *loss, RevLoss: *loss}
	for dst, v := range map[*float64]float64{&s.FwdDelayMs: *fwdDelay, &s.RevDelayMs: *revDelay, &s.FwdLoss: *fwdLoss, &s.RevLoss: *revLoss} {
		if v >= 0 {
			*dst = v
		}
	}
	if err := s.validate(); err != nil {
		log.Fatal(err)
	}
	if len(udps)+len(tcps) == 0 {
		log.Fatal("no route: give -udp or -tcp")
	}
	p := newProxy(s, *seed, *idle)
	p.hasTCP = len(tcps) > 0
	if p.hasTCP && (s.FwdLoss > 0 || s.RevLoss > 0) {
		log.Fatal("a TCP route cannot lose packets; set the loss to 0")
	}

	var routes []route
	for _, spec := range udps {
		listen, target, err := splitRoute(spec)
		if err != nil {
			log.Fatal(err)
		}
		r, err := p.startUDP(listen, target)
		if err != nil {
			log.Fatal(err)
		}
		routes = append(routes, r)
	}
	for _, spec := range tcps {
		listen, target, err := splitRoute(spec)
		if err != nil {
			log.Fatal(err)
		}
		r, err := p.startTCP(listen, target)
		if err != nil {
			log.Fatal(err)
		}
		routes = append(routes, r)
	}

	if *control {
		go func() {
			sc := bufio.NewScanner(os.Stdin)
			for sc.Scan() {
				if err := p.applyCommand(sc.Text()); err != nil {
					log.Printf("control: %v", err)
				} else {
					log.Printf("control: %s", strings.TrimSpace(sc.Text()))
				}
			}
		}()
	}

	log.Printf("ready routes=%d fwd_delay_ms=%g rev_delay_ms=%g fwd_loss=%g rev_loss=%g seed=%d",
		len(routes), s.FwdDelayMs, s.RevDelayMs, s.FwdLoss, s.RevLoss, *seed)
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, syscall.SIGINT, syscall.SIGTERM)
	<-sig

	report := map[string]any{"settings": *p.cur.Load(), "seed": *seed}
	var delivered, dropped int64
	var out []map[string]any
	for _, r := range routes {
		st := r.stats()
		for _, dir := range []string{"forward", "reverse"} {
			c := st[dir].(map[string]int64)
			delivered += c["delivered"]
			dropped += c["dropped"]
		}
		out = append(out, st)
	}
	for _, r := range routes {
		r.close()
	}
	report["routes"] = out
	report["delivered"] = delivered
	report["dropped"] = dropped
	text, _ := json.MarshalIndent(report, "", "  ")
	if *statsPath != "" {
		if err := os.WriteFile(*statsPath, append(text, '\n'), 0o644); err != nil {
			log.Fatal(err)
		}
	}
	log.Printf("exit delivered=%d dropped=%d", delivered, dropped)
}
