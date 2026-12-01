package tsig

import (
	"context"
	"crypto"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/rsa"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"sort"
	"sync"
	"time"

	"github.com/bytemare/frost"
	trsa "github.com/cloudflare/circl/tss/rsa"
)

// Signer selection policies.
const (
	// PolicyFixed always uses the first t signers in configuration order.
	PolicyFixed = "fixed"
	// PolicyFastest uses the t signers with the lowest estimated RTT.
	PolicyFastest = "fastest"
	// PolicyFirst asks all n signers and uses the first t answers. It needs
	// shares that do not depend on the signer set, so it is RSA only.
	PolicyFirst = "first"
	// PolicyHedge runs a FROST session for every t-subset of the HedgeWidth
	// nearest signers and uses the first one to finish. FROST only.
	PolicyHedge = "hedge"
	// PolicyLoad uses the t signers expected to answer soonest, counting the
	// share requests each one still has to compute. It reserves signers per
	// signature and releases them per answer, which the one round of RSA
	// shares allows; it is RSA only.
	PolicyLoad = "load"
)

const (
	signTimeout = 15 * time.Second
	// defaultCommitPool is the number of precomputed FROST commitments kept
	// per signer when Options.CommitPool is zero.
	defaultCommitPool = 256
)

// Options configures a Coordinator.
type Options struct {
	Policy string
	// Transport is one of the Transport constants. Empty means
	// TransportPersistent.
	Transport string
	// Conns is the number of connections per signer a persistent transport
	// keeps. Zero means one. Over TCP, requests on one connection wait
	// behind a lost packet together; more connections shrink that group.
	Conns int
	// HedgeWidth is the number of signers PolicyHedge engages, from t to n.
	// Zero means all n.
	HedgeWidth int
	// HedgeDelayFactor, when positive, makes PolicyHedge start with the t
	// nearest signers alone and widen to HedgeWidth only if they have not
	// answered after this multiple of their expected response time.
	HedgeDelayFactor float64
	// HedgeBudget, when positive, caps the share of signatures that may
	// widen after the delay, for example 0.2 for one in five.
	HedgeBudget float64
	// NudgeDelayFactor, when positive, makes the fixed, fastest and first
	// policies ping the signers that have not answered after this multiple
	// of the expected round trip. Persistent transports only.
	NudgeDelayFactor float64
	// AvoidMisses, when positive, benches a signer that has failed to answer
	// in time this many requests in a row: no signature chooses it until a
	// probe gets an answer from it. It applies to PolicyFastest and to
	// PolicyHedge with HedgeDelayFactor, for FROST and threshold RSA. A
	// request is late after AvoidDelayFactor times the expected response.
	// With PolicyFastest, a threshold RSA signature asks one more signer when
	// one is late, and a FROST signature starts over without the late signers.
	AvoidMisses int
	// AvoidDelayFactor is the multiple of the expected response time after
	// which a request counts as late. Zero means 3.
	AvoidDelayFactor float64
	// AvoidProbe is the time between the pings a benched signer gets. Zero
	// means 500 ms.
	AvoidProbe time.Duration
	// Precompute collects FROST nonce commitments or runs the
	// message-independent ECDSA rounds ahead of time, which leaves one round
	// trip per signature.
	Precompute bool
	// CommitPool is the number of precomputed FROST commitments kept per
	// signer. A pool is refilled, CommitBatch commitments per request, as
	// soon as it is at most half full. Zero means defaultCommitPool; the
	// largest pool is four times maxCommitBatch.
	CommitPool int
	// CommitBatch is the number of commitments one refill request asks
	// for, at most half the pool. Zero means a quarter of the pool.
	CommitBatch int
	// SignerQlogDir, if set, is an existing directory where the QUIC
	// transports write one qlog file per signer connection.
	SignerQlogDir string
	// OnTrace, if set, receives the trace of every signature made through
	// the crypto.Signer interface.
	OnTrace func(*Trace)
}

// Call is one request to one signer.
type Call struct {
	Signer int `json:"signer"`
	// RTTNs runs from just before the request is sent to just after the
	// response is read.
	RTTNs int64 `json:"rtt_ns"`
	// ComputeNs is the handling time the signer reported.
	ComputeNs int64 `json:"compute_ns"`
	// EarlyData reports that the request travelled as QUIC 0-RTT data.
	EarlyData bool `json:"early_data,omitempty"`
}

// Round is one set of parallel requests the coordinator waits for.
type Round struct {
	Name   string `json:"name"`
	WallNs int64  `json:"wall_ns"`
	Calls  []Call `json:"calls"`
}

// Trace records where the time of one signature went.
type Trace struct {
	Scheme     string  `json:"scheme"`
	Threshold  int     `json:"threshold"`
	Signers    int     `json:"signers"`
	Policy     string  `json:"policy"`
	Transport  string  `json:"transport"`
	Precompute bool    `json:"precompute"`
	StartNs    int64   `json:"start_unix_ns"`
	TotalNs    int64   `json:"total_ns"`
	Rounds     []Round `json:"rounds"`
	// PoolMiss reports that a precomputed commitment was not available and
	// had to be fetched during the signature. PoolMissed lists the signers
	// whose FROST commitment pool ran short.
	PoolMiss   bool  `json:"pool_miss,omitempty"`
	PoolMissed []int `json:"pool_missed,omitempty"`
	// HedgeSessions and HedgeShares count the sessions PolicyHedge started
	// and the signature shares it asked signers to compute.
	HedgeSessions int `json:"hedge_sessions,omitempty"`
	HedgeShares   int `json:"hedge_shares,omitempty"`
	// HedgeFired reports that a delayed hedge widened beyond the primary
	// session. HedgeWaitNs is the time the winning session started after
	// the signature began, when that time was not spent fetching
	// commitments.
	HedgeFired  bool  `json:"hedge_fired,omitempty"`
	HedgeWaitNs int64 `json:"hedge_wait_ns,omitempty"`
	// Nudged reports that at least one round pinged a silent signer.
	Nudged bool `json:"nudged,omitempty"`
	// Benched lists the signers AvoidMisses kept out of this signature.
	// Retries counts the times a FROST signature started over because the
	// signers it waited for were late; Rescued reports that a threshold RSA
	// signature asked one more signer for that reason.
	Benched []int `json:"benched,omitempty"`
	Retries int   `json:"retries,omitempty"`
	Rescued bool  `json:"rescued,omitempty"`
}

// Coordinator turns key shares on remote signers into signatures. It
// implements crypto.Signer so a TLS stack can use it as a certificate key.
type Coordinator struct {
	pub       *Public
	public    crypto.PublicKey
	opts      Options
	peers     []*peer
	frostConf *frost.Configuration
	// pools holds precomputed commitments per signer and shard, the first
	// index like peers.
	pools [][]chan *frost.Commitment
	// refills wakes the goroutine that tops up the pool of the same indexes.
	refills [][]chan struct{}
	// ecdsaPools, guarded by ecdsaMu, holds presignatures per signer set,
	// keyed by signerSetKey.
	ecdsaMu    sync.Mutex
	ecdsaPools map[string]*ecdsaPool

	hedgeMu sync.Mutex
	// hedgeTokens is the number of hedges HedgeBudget currently allows.
	hedgeTokens float64

	// loadMu guards the outstanding count of every peer.
	loadMu sync.Mutex

	// done is closed by Close and stops the background goroutines.
	done      chan struct{}
	closeOnce sync.Once
}

// NewCoordinator connects to the signers at addrs, which are listed in signer
// ID order, and measures an initial RTT for each. A signer that runs as
// several processes, each with the same share, is given as their addresses
// separated by "|"; Options.Conns then counts connections per process.
func NewCoordinator(pub *Public, addrs []string, opts Options) (*Coordinator, error) {
	if len(addrs) != pub.Signers {
		return nil, fmt.Errorf("tsig: %d signer addresses for %d signers", len(addrs), pub.Signers)
	}
	if opts.Policy == "" {
		opts.Policy = PolicyFixed
	}
	if opts.Transport == "" {
		opts.Transport = TransportPersistent
	}
	if opts.Conns == 0 {
		opts.Conns = 1
	}
	if opts.Conns < 0 {
		return nil, errors.New("tsig: negative connection count")
	}
	if opts.Policy == PolicyFirst && pub.Scheme != SchemeRSA {
		return nil, errors.New("tsig: policy first needs the rsa scheme")
	}
	if opts.Policy == PolicyLoad && pub.Scheme != SchemeRSA {
		return nil, errors.New("tsig: policy load needs the rsa scheme")
	}
	if opts.Policy == PolicyHedge {
		if pub.Scheme != SchemeFrost {
			return nil, errors.New("tsig: policy hedge needs the frost scheme")
		}
		if opts.HedgeWidth == 0 {
			opts.HedgeWidth = pub.Signers
		}
		if opts.HedgeWidth < pub.Threshold || opts.HedgeWidth > pub.Signers {
			return nil, fmt.Errorf("tsig: hedge width %d outside [%d, %d]", opts.HedgeWidth, pub.Threshold, pub.Signers)
		}
		if opts.HedgeDelayFactor < 0 || opts.HedgeBudget < 0 || opts.HedgeBudget > 1 {
			return nil, errors.New("tsig: hedge delay factor must be >= 0 and hedge budget within [0, 1]")
		}
	}
	if opts.Precompute && pub.Scheme != SchemeFrost && pub.Scheme != SchemeECDSA {
		return nil, errors.New("tsig: precompute needs the frost or ecdsa scheme")
	}
	if err := validateAvoid(&opts, pub.Scheme); err != nil {
		return nil, err
	}
	if opts.CommitPool == 0 {
		opts.CommitPool = defaultCommitPool
	}
	if opts.CommitPool < 4 || opts.CommitPool > 4*maxCommitBatch {
		return nil, fmt.Errorf("tsig: commitment pool %d outside [4, %d]", opts.CommitPool, 4*maxCommitBatch)
	}
	if opts.CommitBatch == 0 {
		opts.CommitBatch = opts.CommitPool / 4
	}
	if opts.CommitBatch < 1 || opts.CommitBatch > opts.CommitPool/2 {
		return nil, fmt.Errorf("tsig: commitment batch %d outside [1, %d]", opts.CommitBatch, opts.CommitPool/2)
	}
	public, err := pub.publicKey()
	if err != nil {
		return nil, err
	}
	c := &Coordinator{
		pub: pub, public: public, opts: opts, hedgeTokens: hedgeBurst,
		ecdsaPools: make(map[string]*ecdsaPool), done: make(chan struct{}),
	}
	// A coordinator that fails to start closes what it opened.
	ok := false
	defer func() {
		if !ok {
			c.Close()
		}
	}()
	if pub.Scheme == SchemeFrost {
		if c.frostConf, err = pub.frostConfig(); err != nil {
			return nil, err
		}
	}
	for i, addr := range addrs {
		p, err := newPeer(i+1, addr, opts.Transport, opts.Conns, opts.SignerQlogDir)
		if err != nil {
			return nil, err
		}
		if pub.Scheme == SchemeECDSA && len(p.addrs) > 1 {
			// The rounds of one ECDSA signature share state on the signer.
			return nil, errors.New("tsig: the ecdsa scheme needs one process per signer")
		}
		c.peers = append(c.peers, p)
	}

	ctx, cancel := context.WithTimeout(context.Background(), signTimeout)
	defer cancel()
	// Open every connection in parallel, then take three RTT samples per
	// signer on connections that are already open.
	var slots int
	for _, p := range c.peers {
		slots += len(p.links)
	}
	opened := make(chan error, slots)
	for _, p := range c.peers {
		for slot := range p.links {
			go func() {
				_, _, err := p.callOn(ctx, slot, OpPing, nil)
				if err != nil {
					err = fmt.Errorf("tsig: signer %d at %s: %w", p.id, p.addrs[slot%len(p.addrs)], err)
				}
				opened <- err
			}()
		}
	}
	for range cap(opened) {
		if err := <-opened; err != nil {
			return nil, err
		}
	}
	for _, p := range c.peers {
		for range 3 {
			if _, _, err := p.call(ctx, OpPing, nil); err != nil {
				return nil, fmt.Errorf("tsig: signer %d: %w", p.id, err)
			}
		}
	}
	if opts.Precompute && pub.Scheme == SchemeECDSA {
		// Wait for a full pool, so that a measurement starts without
		// presigning in the background.
		peers := c.choose()
		if err := c.fillPresigns(peers, c.ecdsaPoolFor(peers)); err != nil {
			return nil, err
		}
	}
	if opts.Precompute && pub.Scheme == SchemeFrost {
		for _, p := range c.peers {
			pools := make([]chan *frost.Commitment, len(p.addrs))
			wakes := make([]chan struct{}, len(p.addrs))
			for shard := range p.addrs {
				pools[shard] = make(chan *frost.Commitment, opts.CommitPool)
				wakes[shard] = make(chan struct{}, 1)
				for len(pools[shard]) <= opts.CommitPool/2 {
					if err := c.refill(ctx, p, shard, pools[shard]); err != nil {
						return nil, err
					}
				}
				go c.keepFilled(p, shard, pools[shard], wakes[shard])
			}
			c.pools = append(c.pools, pools)
			c.refills = append(c.refills, wakes)
		}
	}
	ok = true
	return c, nil
}

// Close stops the goroutines that refill pools and probe benched signers, and
// closes every connection to the signers. Signatures in flight fail. A
// process that keeps one coordinator for its life need not call it.
func (c *Coordinator) Close() error {
	c.closeOnce.Do(func() {
		close(c.done)
		for _, p := range c.peers {
			p.close()
		}
	})
	return nil
}

// closed reports whether Close was called.
func (c *Coordinator) closed() bool {
	select {
	case <-c.done:
		return true
	default:
		return false
	}
}

// pause waits for d and reports false if Close was called meanwhile.
func (c *Coordinator) pause(d time.Duration) bool {
	timer := time.NewTimer(d)
	defer timer.Stop()
	select {
	case <-timer.C:
		return true
	case <-c.done:
		return false
	}
}

// refill fetches one batch of commitments from a shard of p.
func (c *Coordinator) refill(ctx context.Context, p *peer, shard int, pool chan *frost.Commitment) error {
	commitments, _, err := c.fetchCommitments(ctx, p, shard, uint16(c.opts.CommitBatch))
	if err != nil {
		return err
	}
	for _, commitment := range commitments {
		select {
		case pool <- commitment:
		default:
		}
	}
	return nil
}

// keepFilled tops up pool whenever a signature took a commitment from it.
func (c *Coordinator) keepFilled(p *peer, shard int, pool chan *frost.Commitment, wake chan struct{}) {
	for {
		select {
		case <-wake:
		case <-c.done:
			return
		}
		for len(pool) <= c.opts.CommitPool/2 && !c.closed() {
			ctx, cancel := context.WithTimeout(context.Background(), signTimeout)
			err := c.refill(ctx, p, shard, pool)
			cancel()
			if err != nil && !c.pause(100*time.Millisecond) {
				return
			}
		}
	}
}

func (c *Coordinator) fetchCommitments(ctx context.Context, p *peer, shard int, count uint16) ([]*frost.Commitment, Call, error) {
	r, elapsed, err := p.callShard(ctx, shard, OpFrostCommit, binary.BigEndian.AppendUint16(nil, count))
	call := p.record(r, elapsed)
	if err != nil {
		return nil, call, err
	}
	if len(r.payload) == 0 || len(r.payload)%int(count) != 0 {
		return nil, call, errors.New("tsig: malformed commitment batch")
	}
	size := len(r.payload) / int(count)
	commitments := make([]*frost.Commitment, count)
	for i := range commitments {
		commitments[i] = new(frost.Commitment)
		if err := commitments[i].Decode(r.payload[i*size : (i+1)*size]); err != nil {
			return nil, call, err
		}
	}
	return commitments, call, nil
}

// Public returns the key in the certificate.
func (c *Coordinator) Public() crypto.PublicKey { return c.public }

// Sign implements crypto.Signer for the three TLS 1.3 signature schemes this
// package supports: ed25519, rsa_pss_rsae_sha256 and ecdsa_secp256r1_sha256.
func (c *Coordinator) Sign(_ io.Reader, digest []byte, opts crypto.SignerOpts) ([]byte, error) {
	switch c.pub.Scheme {
	case SchemeFrost, SchemePlainEd25519:
		if opts.HashFunc() != crypto.Hash(0) {
			return nil, errors.New("tsig: Ed25519 signs the unhashed message")
		}
	case SchemeECDSA:
		if opts.HashFunc() != crypto.SHA256 {
			return nil, errors.New("tsig: ECDSA supports only SHA-256")
		}
	default:
		if pss, ok := opts.(*rsa.PSSOptions); !ok || pss.Hash != crypto.SHA256 {
			return nil, errors.New("tsig: RSA supports only PSS with SHA-256")
		}
	}
	signature, trace, err := c.SignTraced(context.Background(), digest)
	if err == nil && c.opts.OnTrace != nil {
		c.opts.OnTrace(trace)
	}
	return signature, err
}

// SignTraced signs input, which is the message for Ed25519 schemes and the
// SHA-256 digest for RSA and ECDSA schemes, and verifies the result with the
// standard verifier before returning it.
func (c *Coordinator) SignTraced(ctx context.Context, input []byte) ([]byte, *Trace, error) {
	if c.closed() {
		return nil, nil, errors.New("tsig: coordinator closed")
	}
	ctx, cancel := context.WithTimeout(ctx, signTimeout)
	defer cancel()
	trace := &Trace{
		Scheme: c.pub.Scheme, Threshold: c.pub.Threshold, Signers: c.pub.Signers,
		Policy: c.opts.Policy, Transport: c.opts.Transport, Precompute: c.opts.Precompute,
	}
	start := time.Now()
	trace.StartNs = start.UnixNano()
	if c.avoiding() {
		trace.Benched = c.benchedIDs()
	}

	var signature []byte
	var err error
	switch c.pub.Scheme {
	case SchemePlainEd25519, SchemePlainRSA:
		signature, err = c.signPlain(ctx, input, trace)
	case SchemeRSA:
		signature, err = c.signRSA(ctx, input, trace)
	case SchemeFrost:
		if len(input) > maxFrostMessage {
			// encodeFrostSign writes the length in two bytes.
			return nil, nil, fmt.Errorf("tsig: FROST message of %d bytes exceeds %d", len(input), maxFrostMessage)
		}
		if c.opts.Policy == PolicyHedge {
			signature, err = c.signFrostHedged(ctx, input, trace)
		} else {
			signature, err = c.signFrostRestarting(ctx, input, trace)
		}
	case SchemeECDSA:
		signature, err = c.signECDSA(ctx, input, trace)
	}
	if err != nil {
		return nil, nil, err
	}
	if err := c.verify(input, signature); err != nil {
		return nil, nil, err
	}
	trace.TotalNs = time.Since(start).Nanoseconds()
	return signature, trace, nil
}

func (c *Coordinator) verify(input, signature []byte) error {
	switch public := c.public.(type) {
	case ed25519.PublicKey:
		if !ed25519.Verify(public, input, signature) {
			return errors.New("tsig: combined Ed25519 signature does not verify")
		}
	case *rsa.PublicKey:
		return rsa.VerifyPSS(public, crypto.SHA256, input, signature, pssOptions)
	case *ecdsa.PublicKey:
		if !ecdsa.VerifyASN1(public, input, signature) {
			return errors.New("tsig: combined ECDSA signature does not verify")
		}
	}
	return nil
}

// nearest returns the count signers with the lowest RTT estimate. Benched
// signers come last.
func (c *Coordinator) nearest(count int) []*peer {
	return c.nearestExcept(count, nil)
}

// nearestExcept is nearest without the signers in exclude, when enough are
// left.
func (c *Coordinator) nearestExcept(count int, exclude map[*peer]bool) []*peer {
	if !c.avoiding() && len(exclude) == 0 {
		peers := append([]*peer(nil), c.peers...)
		byEstimate(peers, nil)
		return peers[:count]
	}
	peers := c.rank(exclude)
	if len(peers) < count {
		peers = c.rank(nil)
	}
	return peers[:count]
}

// byEstimate sorts peers by RTT estimate, nearest first, keeping the order of
// equal ones. When benched is not nil, the peers it marks come after all the
// others. The estimates are read once before sorting: answers that arrive
// meanwhile change them, and a comparison that changes during the sort leaves
// the order undefined.
func byEstimate(peers []*peer, benched map[*peer]bool) {
	estimates := make(map[*peer]float64, len(peers))
	for _, p := range peers {
		estimates[p] = p.estimate()
	}
	sort.SliceStable(peers, func(i, j int) bool {
		if benched[peers[i]] != benched[peers[j]] {
			return !benched[peers[i]]
		}
		return estimates[peers[i]] < estimates[peers[j]]
	})
}

// leastLoaded returns the count signers expected to answer a share request
// soonest and reserves one request on each; release ends a reservation. The
// expected time is the RTT estimate plus the signer's compute time for the
// requests reserved on it and for this one, so idle signers are taken in
// order of RTT and a busy near signer gives way to an idle far one once its
// queue outweighs the difference in RTT.
func (c *Coordinator) leastLoaded(count int) []*peer {
	c.loadMu.Lock()
	defer c.loadMu.Unlock()
	expected := make(map[*peer]float64, len(c.peers))
	for _, p := range c.peers {
		rtt, service := p.estimates()
		expected[p] = rtt + float64(p.outstanding+1)*service
	}
	peers := append([]*peer(nil), c.peers...)
	sort.SliceStable(peers, func(i, j int) bool { return expected[peers[i]] < expected[peers[j]] })
	for _, p := range peers[:count] {
		p.outstanding++
	}
	return peers[:count]
}

func (c *Coordinator) release(p *peer) {
	c.loadMu.Lock()
	p.outstanding--
	c.loadMu.Unlock()
}

// choose returns the signers a signature will use, per the policy.
func (c *Coordinator) choose() []*peer { return c.chooseExcept(nil) }

// chooseExcept is choose without the signers in exclude, which only
// PolicyFastest honours.
func (c *Coordinator) chooseExcept(exclude map[*peer]bool) []*peer {
	switch c.opts.Policy {
	case PolicyFirst:
		return c.peers
	case PolicyFastest:
		return c.nearestExcept(c.pub.Threshold, exclude)
	case PolicyLoad:
		return c.leastLoaded(c.pub.Threshold)
	}
	return c.peers[:c.pub.Threshold]
}

// stallSlack is added to stall delays to cover signer compute time.
const stallSlack = 2 * time.Millisecond

// stallDelay is how long to wait for peers before treating them as stalled:
// factor times the round trip to the farthest of them, plus stallSlack.
func (c *Coordinator) stallDelay(peers []*peer, factor float64) time.Duration {
	var farthest float64
	for _, p := range peers {
		farthest = max(farthest, p.estimate())
	}
	return time.Duration(factor*farthest) + stallSlack
}

type callResult struct {
	peer  *peer
	reply reply
	call  Call
	err   error
}

// fanOut sends the request built by payload to every peer in parallel and
// returns once need of them answered. Answers that arrive later are dropped.
// A peer listed in shards is reached on that shard, the others on their next
// connection in turn.
//
// With Options.AvoidMisses and need equal to the number of peers, a peer that
// has not answered after lateAfter counts as a miss. A threshold RSA round
// then asks the nearest signer it did not ask yet. Any other round returns a
// stallError once every peer it still waits for is late.
func (c *Coordinator) fanOut(
	ctx context.Context, name string, peers []*peer, shards map[*peer]int, need int, op Op,
	payload func(*peer) []byte, trace *Trace,
) ([]callResult, error) {
	start := time.Now()
	reserved := c.opts.Policy == PolicyLoad && op == OpRSAShare
	avoid := c.avoiding() && need == len(peers)
	results := make(chan callResult, len(peers)+len(c.peers))
	slots := make(map[*peer]int, len(peers))
	launch := func(p *peer) {
		slot := p.pick()
		if shard, ok := shards[p]; ok {
			slot = p.slotOf(shard)
		}
		slots[p] = slot
		go func() {
			r, elapsed, err := p.callOn(ctx, slot, op, payload(p))
			if reserved {
				c.release(p)
			}
			results <- callResult{peer: p, reply: r, err: err, call: p.record(r, elapsed)}
		}()
	}
	for _, p := range peers {
		launch(p)
	}
	// A request or response lost on an otherwise idle TCP connection waits
	// for a retransmission timer of about 200 ms, and on an idle QUIC
	// connection for a probe timeout. Another packet on the same connection
	// lets the sender notice the gap and retransmit within a round trip, so
	// a ping goes, on the connection that carries the request, to every
	// signer still silent after the nudge delay.
	var nudge <-chan time.Time
	if c.opts.NudgeDelayFactor > 0 && !transportKinds[c.opts.Transport].perRequest {
		nudge = time.After(c.stallDelay(peers, c.opts.NudgeDelayFactor))
	}
	answered := make(map[*peer]bool, len(peers))
	var done []callResult
	var failures []error
	// lateAt is the time after which a peer counts as late; late holds the
	// peers already counted.
	lateAt := make(map[*peer]time.Time, len(peers))
	late := make(map[*peer]bool, len(peers))
	var lateTimer *time.Timer
	var lateC <-chan time.Time
	arm := func() {
		var next time.Time
		for _, p := range peers {
			if !answered[p] && !late[p] && (next.IsZero() || lateAt[p].Before(next)) {
				next = lateAt[p]
			}
		}
		if lateTimer != nil {
			lateTimer.Stop()
			lateTimer, lateC = nil, nil
		}
		if !next.IsZero() {
			lateTimer = time.NewTimer(time.Until(next))
			lateC = lateTimer.C
		}
	}
	if avoid {
		for _, p := range peers {
			lateAt[p] = start.Add(c.lateAfter(p))
		}
		arm()
		defer func() {
			if lateTimer != nil {
				lateTimer.Stop()
			}
		}()
	}
	// stalled lists the peers the round still waits for, when all of them
	// are late.
	stalled := func() []*peer {
		var waiting []*peer
		for _, p := range peers {
			if answered[p] {
				continue
			}
			if !late[p] {
				return nil
			}
			waiting = append(waiting, p)
		}
		return waiting
	}
	for len(answered) < len(peers) {
		var result callResult
		select {
		case result = <-results:
		case <-nudge:
			nudge = nil
			trace.Nudged = true
			for _, p := range peers {
				if !answered[p] {
					go p.callOn(ctx, slots[p], OpPing, nil)
				}
			}
			continue
		case <-lateC:
			now := time.Now()
			lateC = nil
			var fresh []*peer
			for _, p := range peers {
				if !answered[p] && !late[p] && !now.Before(lateAt[p]) {
					late[p] = true
					c.noteMiss(p)
					fresh = append(fresh, p)
				}
			}
			if op == OpRSAShare {
				for range fresh {
					extra := c.spare(peers)
					if extra == nil {
						break
					}
					trace.Rescued = true
					peers = append(peers, extra)
					lateAt[extra] = now.Add(c.lateAfter(extra))
					launch(extra)
				}
			} else if waiting := stalled(); waiting != nil {
				return nil, &stallError{peers: waiting}
			}
			arm()
			continue
		}
		answered[result.peer] = true
		if result.err != nil {
			if avoid && ctx.Err() == nil {
				c.noteMiss(result.peer)
			}
			failures = append(failures, fmt.Errorf("signer %d: %w", result.peer.id, result.err))
			if len(peers)-len(failures) < need {
				return nil, fmt.Errorf("tsig: round %s: %w", name, errors.Join(failures...))
			}
			continue
		}
		if avoid {
			result.peer.noteAnswer()
		}
		done = append(done, result)
		if len(done) == need {
			break
		}
		if avoid && op != OpRSAShare {
			if waiting := stalled(); waiting != nil {
				return nil, &stallError{peers: waiting}
			}
		}
	}
	round := Round{Name: name, WallNs: time.Since(start).Nanoseconds()}
	for _, result := range done {
		round.Calls = append(round.Calls, result.call)
	}
	trace.Rounds = append(trace.Rounds, round)
	return done, nil
}

func (c *Coordinator) signPlain(ctx context.Context, input []byte, trace *Trace) ([]byte, error) {
	done, err := c.fanOut(ctx, "sign", c.peers[:1], nil, 1, OpPlainSign, func(*peer) []byte { return input }, trace)
	if err != nil {
		return nil, err
	}
	return done[0].reply.payload, nil
}

func (c *Coordinator) signRSA(ctx context.Context, digest []byte, trace *Trace) ([]byte, error) {
	public := c.public.(*rsa.PublicKey)
	// Every signer must sign the same padded value, so the coordinator picks
	// the PSS salt.
	padder := &trsa.PSSPadder{Rand: rand.Reader, Opts: pssOptions}
	padded, err := padder.Pad(public, crypto.SHA256, digest)
	if err != nil {
		return nil, err
	}
	done, err := c.fanOut(ctx, "share", c.choose(), nil, c.pub.Threshold, OpRSAShare, func(*peer) []byte { return padded }, trace)
	if err != nil {
		return nil, err
	}
	shares := make([]trsa.SignShare, len(done))
	for i, result := range done {
		if err := shares[i].UnmarshalBinary(result.reply.payload); err != nil {
			return nil, err
		}
	}
	return trsa.CombineSignShares(public, uint(c.pub.Signers), uint(c.pub.Threshold), shares, padded)
}

// signFrostRestarting is signFrost; with Options.AvoidMisses it starts over
// without the signers that stalled a round, up to maxStallRetries times. The
// commitments of the failed attempt stay used: a nonce signs once.
func (c *Coordinator) signFrostRestarting(ctx context.Context, message []byte, trace *Trace) ([]byte, error) {
	var exclude map[*peer]bool
	for attempt := 0; ; attempt++ {
		signature, err := c.signFrost(ctx, message, trace, exclude)
		var stall *stallError
		if err == nil || !errors.As(err, &stall) || attempt == maxStallRetries {
			return signature, err
		}
		trace.Retries++
		trace.Rounds, trace.PoolMiss, trace.PoolMissed = nil, false, nil
		if exclude == nil {
			exclude = map[*peer]bool{}
		}
		for _, p := range stall.peers {
			exclude[p] = true
		}
	}
}

func (c *Coordinator) signFrost(ctx context.Context, message []byte, trace *Trace, exclude map[*peer]bool) ([]byte, error) {
	peers := c.chooseExcept(exclude)
	list := make(frost.CommitmentList, 0, len(peers))
	// The commitment and the sign request of a signer go to one shard.
	shards := make(map[*peer]int, len(peers))
	for _, p := range peers {
		shards[p] = p.pickShard()
	}

	var missing []*peer
	if c.opts.Precompute {
		for _, p := range peers {
			select {
			case commitment := <-c.pools[p.id-1][shards[p]]:
				list = append(list, commitment)
			default:
				missing = append(missing, p)
				trace.PoolMissed = append(trace.PoolMissed, p.id)
			}
			select {
			case c.refills[p.id-1][shards[p]] <- struct{}{}:
			default:
			}
		}
		trace.PoolMiss = len(missing) > 0
	} else {
		missing = peers
	}
	if len(missing) > 0 {
		one := binary.BigEndian.AppendUint16(nil, 1)
		done, err := c.fanOut(ctx, "commit", missing, shards, len(missing), OpFrostCommit, func(*peer) []byte { return one }, trace)
		if err != nil {
			return nil, err
		}
		for _, result := range done {
			commitment := new(frost.Commitment)
			if err := commitment.Decode(result.reply.payload); err != nil {
				return nil, err
			}
			list = append(list, commitment)
		}
	}
	list.Sort()

	request := encodeFrostSign(message, []frost.CommitmentList{list})
	done, err := c.fanOut(ctx, "sign", peers, shards, len(peers), OpFrostSign, func(*peer) []byte { return request }, trace)
	if err != nil {
		return nil, err
	}
	var shares []*frost.SignatureShare
	for _, result := range done {
		received, err := decodeShares(result.reply.payload, 1)
		if err != nil {
			return nil, err
		}
		shares = append(shares, received...)
	}
	return c.aggregateFrost(message, shares, list)
}

// decodeShares splits a sign response into its count signature shares.
func decodeShares(payload []byte, count int) ([]*frost.SignatureShare, error) {
	if len(payload) == 0 || len(payload)%count != 0 {
		return nil, errors.New("tsig: malformed signature share batch")
	}
	size := len(payload) / count
	shares := make([]*frost.SignatureShare, count)
	for i := range shares {
		shares[i] = new(frost.SignatureShare)
		if err := shares[i].Decode(payload[i*size : (i+1)*size]); err != nil {
			return nil, err
		}
	}
	return shares, nil
}

// aggregateFrost combines the shares of one session into an Ed25519
// signature. Shares are not verified one by one; SignTraced verifies the
// combined signature, which fails if any share is wrong.
func (c *Coordinator) aggregateFrost(message []byte, shares []*frost.SignatureShare, list frost.CommitmentList) ([]byte, error) {
	frostMu.Lock()
	signature, err := c.frostConf.AggregateSignatures(message, shares, list, false)
	frostMu.Unlock()
	if err != nil {
		return nil, err
	}
	return append(signature.R.Encode(), signature.Z.Encode()...), nil
}
