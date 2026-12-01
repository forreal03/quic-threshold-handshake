package tsig

import (
	"encoding/binary"
	"testing"

	"github.com/bytemare/frost"
)

// A FROST nonce must sign once. A second signature share made with the same
// nonce and a different message reveals the key share. The signer relies on
// the frost library, which erases the nonce after it made a share. This test
// checks that a signer refuses a second sign request that names the same
// commitment, for the same message and for another one, and that a fresh
// commitment still works.
func TestFrostRefusesSecondSignWithSameCommitment(t *testing.T) {
	_, shares := deal(t, SchemeFrost, 2, 3)
	signers := make([]*Signer, 2)
	commitments := make([]*frost.Commitment, 2)
	commit := func(i int) *frost.Commitment {
		out, err := signers[i].handle(OpFrostCommit, binary.BigEndian.AppendUint16(nil, 1))
		if err != nil {
			t.Fatalf("signer %d commit: %v", i+1, err)
		}
		c := new(frost.Commitment)
		if err := c.Decode(out); err != nil {
			t.Fatal(err)
		}
		return c
	}
	for i := range signers {
		s, err := NewSigner(shares[i])
		if err != nil {
			t.Fatal(err)
		}
		signers[i] = s
		commitments[i] = commit(i)
	}

	list := frost.CommitmentList{commitments[0], commitments[1]}
	first := encodeFrostSign([]byte("message one"), []frost.CommitmentList{list})
	if _, err := signers[0].handle(OpFrostSign, first); err != nil {
		t.Fatalf("first sign request: %v", err)
	}
	if _, err := signers[0].handle(OpFrostSign, first); err == nil {
		t.Fatal("signer accepted a second sign request with the same commitment and message")
	}
	other := encodeFrostSign([]byte("message two"), []frost.CommitmentList{list})
	if _, err := signers[0].handle(OpFrostSign, other); err == nil {
		t.Fatal("signer accepted a sign request for another message with the same commitment")
	}

	// A new commitment of the same signer still works, so the refusal is
	// about the used nonce and not about the signer.
	fresh := frost.CommitmentList{commit(0), commitments[1]}
	again := encodeFrostSign([]byte("message two"), []frost.CommitmentList{fresh})
	if _, err := signers[0].handle(OpFrostSign, again); err != nil {
		t.Fatalf("sign request with a fresh commitment: %v", err)
	}
}
