// One round of parallel requests to signers.

package tsig

import (
	"context"
	"errors"
	"fmt"
	"time"
)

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
