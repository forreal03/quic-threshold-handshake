// Choosing the signers of a signature.

package tsig

import (
	"sort"
)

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
