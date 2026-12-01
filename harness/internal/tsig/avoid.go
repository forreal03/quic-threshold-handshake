package tsig

import (
	"context"
	"errors"
	"fmt"
	"sort"
	"time"
)

// Avoiding stalled signers.
//
// PolicyFastest and a delayed PolicyHedge choose the signers with the lowest
// RTT estimate. A signer that stops answering sends no sample, so its
// estimate stays low and every later signature chooses it again. With
// Options.AvoidMisses set, the coordinator counts the answers a signer fails
// to give in time. After that many in a row it benches the signer: no
// signature chooses it, and a probe pings it until it answers.

const (
	defaultAvoidDelayFactor = 3.0
	defaultAvoidProbe       = 500 * time.Millisecond
	// maxStallRetries is the number of times a FROST signature starts over
	// without the signers that stalled it.
	maxStallRetries = 2
)

// stallError reports a round that waits only for signers that are late.
type stallError struct {
	peers []*peer
}

func (e *stallError) Error() string {
	ids := make([]int, len(e.peers))
	for i, p := range e.peers {
		ids[i] = p.id
	}
	return fmt.Sprintf("tsig: signers %v did not answer in time", ids)
}

func (c *Coordinator) avoiding() bool { return c.opts.AvoidMisses > 0 }

// lateAfter is how long after a request p is counted late: the factor times
// its expected response, which is its RTT estimate plus its compute time,
// plus stallSlack.
func (c *Coordinator) lateAfter(p *peer) time.Duration {
	rtt, service := p.estimates()
	return time.Duration(c.opts.AvoidDelayFactor*(rtt+service)) + stallSlack
}

// noteAnswer records that p answered, which ends its run of misses.
func (p *peer) noteAnswer() {
	p.mu.Lock()
	p.misses = 0
	p.mu.Unlock()
}

// noteMiss records that p did not answer in time or failed. It benches p
// after Options.AvoidMisses misses in a row and starts the probe.
func (c *Coordinator) noteMiss(p *peer) {
	p.mu.Lock()
	p.misses++
	bench := !p.benched && p.misses >= c.opts.AvoidMisses
	if bench {
		p.benched = true
	}
	p.mu.Unlock()
	if bench {
		go c.probe(p)
	}
}

func (p *peer) isBenched() bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.benched
}

// probe pings the benched signer every Options.AvoidProbe until it answers.
// A ping that gets no answer closes the signer's connections, so the next
// one dials again; a signer that restarted would not answer on the old one.
func (c *Coordinator) probe(p *peer) {
	for {
		time.Sleep(c.opts.AvoidProbe)
		ctx, cancel := context.WithTimeout(context.Background(), max(c.opts.AvoidProbe, 200*time.Millisecond))
		_, _, err := p.call(ctx, OpPing, nil)
		cancel()
		if err == nil {
			p.mu.Lock()
			p.benched, p.misses = false, 0
			p.mu.Unlock()
			return
		}
		p.failLinks(err)
	}
}

// failLinks closes every persistent connection of p.
func (p *peer) failLinks(err error) {
	p.mu.Lock()
	links := append([]link(nil), p.links...)
	p.mu.Unlock()
	for _, l := range links {
		if l != nil {
			l.fail(err)
		}
	}
}

// benchedIDs lists the benched signers, for the trace.
func (c *Coordinator) benchedIDs() []int {
	var ids []int
	for _, p := range c.peers {
		if p.isBenched() {
			ids = append(ids, p.id)
		}
	}
	return ids
}

// rank returns the signers by RTT estimate, nearest first, without those in
// exclude. When avoiding, benched signers come after all the others.
func (c *Coordinator) rank(exclude map[*peer]bool) []*peer {
	peers := make([]*peer, 0, len(c.peers))
	for _, p := range c.peers {
		if !exclude[p] {
			peers = append(peers, p)
		}
	}
	benched := map[*peer]bool{}
	if c.avoiding() {
		for _, p := range peers {
			benched[p] = p.isBenched()
		}
	}
	sort.SliceStable(peers, func(i, j int) bool {
		if benched[peers[i]] != benched[peers[j]] {
			return !benched[peers[i]]
		}
		return peers[i].estimate() < peers[j].estimate()
	})
	return peers
}

// spare returns the nearest signer outside have that is not benched, or nil.
func (c *Coordinator) spare(have []*peer) *peer {
	in := make(map[*peer]bool, len(have))
	for _, p := range have {
		in[p] = true
	}
	for _, p := range c.rank(in) {
		if !p.isBenched() {
			return p
		}
	}
	return nil
}

func validateAvoid(c *Options, scheme string) error {
	if c.AvoidMisses < 0 || c.AvoidDelayFactor < 0 || c.AvoidProbe < 0 {
		return errors.New("tsig: avoid options must not be negative")
	}
	if c.AvoidMisses == 0 {
		return nil
	}
	if scheme != SchemeFrost && scheme != SchemeRSA {
		return errors.New("tsig: avoiding stalled signers needs the frost or rsa scheme")
	}
	if c.Policy != PolicyFastest && !(c.Policy == PolicyHedge && c.HedgeDelayFactor > 0) {
		return errors.New("tsig: avoiding stalled signers needs the fastest policy or a delayed hedge")
	}
	if c.AvoidDelayFactor == 0 {
		c.AvoidDelayFactor = defaultAvoidDelayFactor
	}
	if c.AvoidProbe == 0 {
		c.AvoidProbe = defaultAvoidProbe
	}
	return nil
}
