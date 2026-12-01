package tsig

import (
	"context"
	"crypto"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/rsa"
	"errors"
	"fmt"
	"io"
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
