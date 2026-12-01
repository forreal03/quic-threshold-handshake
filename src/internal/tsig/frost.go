// FROST signatures: commitments, the two rounds, aggregation.

package tsig

import (
	"context"
	"encoding/binary"
	"errors"
	"time"

	"github.com/bytemare/frost"
)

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
