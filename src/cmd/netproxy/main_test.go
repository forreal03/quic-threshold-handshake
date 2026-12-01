package main

import (
	"encoding/binary"
	"io"
	"math"
	"net"
	"os"
	"sort"
	"strconv"
	"testing"
	"time"
)

// The tests measure the proxy with an echo server on loopback. They check the
// delay and the loss against the limits of the task and print the numbers, so
// that "go test -v" gives the values that the documentation cites.
//
// The echo server, the proxy and the sender run in this one process. Pin it
// to a few CPUs with taskset for a stable result.

func startEcho(t *testing.T) string {
	t.Helper()
	c, err := net.ListenUDP("udp", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	_ = c.SetReadBuffer(8 << 20)
	t.Cleanup(func() { c.Close() })
	go func() {
		buf := make([]byte, 2048)
		for {
			n, from, err := c.ReadFromUDPAddrPort(buf)
			if err != nil {
				return
			}
			_, _ = c.WriteToUDPAddrPort(buf[:n], from)
		}
	}()
	return c.LocalAddr().String()
}

// probe sends count packets at the given rate through the route and returns
// the round-trip times in milliseconds of the ones that came back.
func probe(t *testing.T, listen string, count int, pps float64) (rtts []float64, sent int) {
	t.Helper()
	conn, err := net.Dial("udp", listen)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.Close()
	_ = conn.(*net.UDPConn).SetReadBuffer(8 << 20)
	base := time.Now()
	got := make(chan []float64, 1)
	go func() {
		var out []float64
		buf := make([]byte, 64)
		for {
			_ = conn.SetReadDeadline(time.Now().Add(700 * time.Millisecond))
			n, err := conn.Read(buf)
			now := time.Since(base)
			if err != nil {
				break
			}
			if n >= 8 {
				sentAt := time.Duration(binary.BigEndian.Uint64(buf[:8]))
				out = append(out, float64(now-sentAt)/1e6)
			}
		}
		got <- out
	}()
	interval := time.Duration(float64(time.Second) / pps)
	start := time.Now()
	pkt := make([]byte, 64)
	for i := 0; i < count; i++ {
		if d := time.Until(start.Add(time.Duration(i) * interval)); d > 0 {
			time.Sleep(d)
		}
		binary.BigEndian.PutUint64(pkt, uint64(time.Since(base)))
		if _, err := conn.Write(pkt); err != nil {
			t.Fatal(err)
		}
		sent++
	}
	return <-got, sent
}

func quantile(v []float64, q float64) float64 {
	s := append([]float64(nil), v...)
	sort.Float64s(s)
	return s[max(0, int(math.Ceil(q*float64(len(s))))-1)]
}

func envFloat(name string, def float64) float64 {
	if v, err := strconv.ParseFloat(os.Getenv(name), 64); err == nil {
		return v
	}
	return def
}

func startRoute(t *testing.T, s settings, target string) *udpRoute {
	t.Helper()
	p := newProxy(s, 1, time.Minute)
	r, err := p.startUDP("127.0.0.1:0", target)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(r.close)
	return r
}

func TestUDPRoundTripDelay(t *testing.T) {
	echo := startEcho(t)
	for _, rtt := range []float64{5, 20, 100} {
		t.Run(strconv.FormatFloat(rtt, 'f', -1, 64)+"ms", func(t *testing.T) {
			r := startRoute(t, settings{FwdDelayMs: rtt / 2, RevDelayMs: rtt / 2}, echo)
			rtts, sent := probe(t, r.listen, 600, 200)
			if len(rtts) != sent {
				t.Fatalf("%d of %d packets came back", len(rtts), sent)
			}
			p50, p99 := quantile(rtts, 0.5), quantile(rtts, 0.99)
			t.Logf("rtt=%gms n=%d median=%.3f (%+.3f) p99=%.3f (%+.3f) max=%.3f", rtt, len(rtts), p50, p50-rtt, p99, p99-rtt, quantile(rtts, 1))
			if math.Abs(p50-rtt) > 0.3 {
				t.Errorf("median %.3f ms differs from %g ms by more than 0.3 ms", p50, rtt)
			}
			if math.Abs(p99-rtt) > 1 {
				t.Errorf("p99 %.3f ms differs from %g ms by more than 1 ms", p99, rtt)
			}
		})
	}
}

func TestUDPLoss(t *testing.T) {
	echo := startEcho(t)
	for _, direction := range []string{"forward", "reverse"} {
		t.Run(direction, func(t *testing.T) {
			s := settings{FwdDelayMs: 1, RevDelayMs: 1}
			if direction == "forward" {
				s.FwdLoss = 2
			} else {
				s.RevLoss = 2
			}
			r := startRoute(t, s, echo)
			rtts, sent := probe(t, r.listen, 20000, 4000)
			lost := 1 - float64(len(rtts))/float64(sent)
			c := &r.fwdCnt
			if direction == "reverse" {
				c = &r.revCnt
			}
			counted := float64(c.dropped.Load()) / float64(c.received.Load())
			t.Logf("%s loss 2%%: sent=%d returned=%d observed loss=%.3f%% counted loss=%.3f%%", direction, sent, len(rtts), lost*100, counted*100)
			if lost < 0.015 || lost > 0.025 {
				t.Errorf("observed loss %.3f%% is outside 1.5-2.5%%", lost*100)
			}
		})
	}
}

// TestUDPLoad records the delay under a packet rate that makes the proxy work.
// It asserts only a loose bound; the numbers are what counts.
func TestUDPLoad(t *testing.T) {
	echo := startEcho(t)
	for _, pps := range []float64{1000, 5000, 20000} {
		t.Run(strconv.FormatFloat(pps, 'f', -1, 64)+"pps", func(t *testing.T) {
			rtt := 20.0
			r := startRoute(t, settings{FwdDelayMs: rtt / 2, RevDelayMs: rtt / 2}, echo)
			count := int(pps * envFloat("NETPROXY_LOAD_SECONDS", 3))
			rtts, sent := probe(t, r.listen, count, pps)
			p50, p99 := quantile(rtts, 0.5), quantile(rtts, 0.99)
			t.Logf("load %gpps rtt=%gms sent=%d returned=%d median=%.3f (%+.3f) p99=%.3f (%+.3f) max=%.3f",
				pps, rtt, sent, len(rtts), p50, p50-rtt, p99, p99-rtt, quantile(rtts, 1))
			if len(rtts) < sent*99/100 {
				t.Errorf("only %d of %d packets came back", len(rtts), sent)
			}
		})
	}
}

// TestUDPClients checks that several client addresses get their own answers.
func TestUDPClients(t *testing.T) {
	echo := startEcho(t)
	r := startRoute(t, settings{FwdDelayMs: 2, RevDelayMs: 2}, echo)
	for i := 0; i < 20; i++ {
		conn, err := net.Dial("udp", r.listen)
		if err != nil {
			t.Fatal(err)
		}
		msg := []byte("client-" + strconv.Itoa(i))
		_, _ = conn.Write(msg)
		_ = conn.SetReadDeadline(time.Now().Add(time.Second))
		buf := make([]byte, 64)
		n, err := conn.Read(buf)
		if err != nil || string(buf[:n]) != string(msg) {
			t.Fatalf("client %d got %q, %v", i, buf[:n], err)
		}
		conn.Close()
	}
	if got := r.stats()["sessions_total"]; got != 20 {
		t.Errorf("sessions_total = %v, want 20", got)
	}
}

func TestTCPDelay(t *testing.T) {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()
	go func() {
		for {
			c, err := ln.Accept()
			if err != nil {
				return
			}
			go func() { defer c.Close(); _, _ = io.Copy(c, c) }()
		}
	}()
	const rtt = 20.0
	p := newProxy(settings{FwdDelayMs: rtt / 2, RevDelayMs: rtt / 2}, 1, time.Minute)
	p.hasTCP = true
	r, err := p.startTCP("127.0.0.1:0", ln.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	defer r.close()

	var first, later []float64
	for i := 0; i < 20; i++ {
		start := time.Now()
		c, err := net.Dial("tcp", r.listen)
		if err != nil {
			t.Fatal(err)
		}
		buf := make([]byte, 8)
		for j := 0; j < 3; j++ {
			at := time.Now()
			_, _ = c.Write([]byte("12345678"))
			if _, err := io.ReadFull(c, buf); err != nil {
				t.Fatal(err)
			}
			if j == 0 {
				first = append(first, float64(time.Since(start))/1e6)
			} else {
				later = append(later, float64(time.Since(at))/1e6)
			}
		}
		c.Close()
	}
	t.Logf("tcp rtt=%gms: connect+first exchange median=%.3f, later exchanges median=%.3f", rtt, quantile(first, 0.5), quantile(later, 0.5))
	if d := math.Abs(quantile(first, 0.5) - 2*rtt); d > 0.5 {
		t.Errorf("connect and first exchange differ from two round trips by %.3f ms", d)
	}
	if d := math.Abs(quantile(later, 0.5) - rtt); d > 0.5 {
		t.Errorf("later exchange differs from one round trip by %.3f ms", d)
	}
}

func TestControlCommand(t *testing.T) {
	p := newProxy(settings{}, 1, time.Minute)
	if err := p.applyCommand("set fwd-delay-ms=12.5 rev-loss=3"); err != nil {
		t.Fatal(err)
	}
	if s := *p.cur.Load(); s.FwdDelayMs != 12.5 || s.RevLoss != 3 {
		t.Errorf("settings = %+v", s)
	}
	if err := p.applyCommand("set fwd-loss=101"); err == nil {
		t.Error("a loss above 100 percent was accepted")
	}
	p.hasTCP = true
	if err := p.applyCommand("set fwd-loss=1"); err == nil {
		t.Error("a loss on a TCP proxy was accepted")
	}
}
