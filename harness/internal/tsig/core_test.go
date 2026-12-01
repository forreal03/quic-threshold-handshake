package tsig

import (
	"bytes"
	"context"
	"encoding/binary"
	"errors"
	"net"
	"runtime"
	"strings"
	"testing"
	"time"
)

// The wire format bounds what a peer can make the other side allocate and
// rejects headers too short to name a request.
func TestWireFrames(t *testing.T) {
	var buf bytes.Buffer
	if err := writeRequest(&buf, OpRSAShare, 7, []byte("payload")); err != nil {
		t.Fatal(err)
	}
	body, err := readFrame(&buf)
	if err != nil {
		t.Fatal(err)
	}
	op, id, payload, err := parseRequest(body)
	if err != nil || op != OpRSAShare || id != 7 || string(payload) != "payload" {
		t.Fatalf("request round trip: op %d id %d payload %q err %v", op, id, payload, err)
	}

	buf.Reset()
	if err := writeResponse(&buf, 9, 1234, []byte("share"), nil); err != nil {
		t.Fatal(err)
	}
	body, _ = readFrame(&buf)
	id, r, err := parseResponse(body)
	if err != nil || id != 9 || r.computeNs != 1234 || string(r.payload) != "share" {
		t.Fatalf("response round trip: id %d reply %+v err %v", id, r, err)
	}

	// A signer-side error keeps the request ID, so the multiplexer can
	// hand it to the request that caused it.
	buf.Reset()
	writeResponse(&buf, 11, 0, nil, errors.New("no share"))
	body, _ = readFrame(&buf)
	if id, _, err := parseResponse(body); id != 11 || err == nil || !strings.Contains(err.Error(), "no share") {
		t.Fatalf("error response: id %d err %v", id, err)
	}

	if _, _, _, err := parseRequest(make([]byte, requestHeader-1)); err == nil {
		t.Error("short request accepted")
	}
	if _, _, err := parseResponse(make([]byte, responseHeader-1)); err == nil {
		t.Error("short response accepted")
	}
	var huge [4]byte
	binary.BigEndian.PutUint32(huge[:], maxFrame+1)
	if _, err := readFrame(bytes.NewReader(huge[:])); err == nil {
		t.Error("frame above the limit accepted")
	}
}

// A request in flight on a connection that breaks must fail at once, not wait
// for the signature timeout, and so must a request whose context ends.
func TestMuxConnFailsPendingRequests(t *testing.T) {
	client, server := net.Pipe()
	m := newMuxConn(client)
	read := make(chan struct{})
	go func() {
		readFrame(server) // the request; never answered
		close(read)
	}()
	errs := make(chan error, 1)
	go func() {
		_, err := m.roundTrip(context.Background(), OpPing, nil)
		errs <- err
	}()
	<-read
	server.Close()
	select {
	case err := <-errs:
		if err == nil {
			t.Fatal("request on a broken connection succeeded")
		}
	case <-time.After(5 * time.Second):
		t.Fatal("request on a broken connection still waits")
	}
	if !m.broken() {
		t.Error("connection not marked broken")
	}
	if _, err := m.roundTrip(context.Background(), OpPing, nil); err == nil {
		t.Error("request after the break succeeded")
	}

	client, server = net.Pipe()
	defer server.Close()
	m = newMuxConn(client)
	go func() {
		for {
			if _, err := readFrame(server); err != nil {
				return
			}
		}
	}()
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()
	if _, err := m.roundTrip(ctx, OpPing, nil); err == nil || !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("cancelled request: %v", err)
	}
	m.mu.Lock()
	left := len(m.pending)
	m.mu.Unlock()
	if left != 0 {
		t.Errorf("%d requests left pending after cancel", left)
	}
}

// byEstimate orders by estimate and keeps configuration order among equal
// ones; benched signers go last.
func TestByEstimateOrder(t *testing.T) {
	var peers []*peer
	for i, rtt := range []float64{30, 10, 20, 10} {
		p := &peer{id: i + 1}
		p.observe(rtt, 0)
		peers = append(peers, p)
	}
	ids := func(ps []*peer) []int {
		var out []int
		for _, p := range ps {
			out = append(out, p.id)
		}
		return out
	}
	sorted := append([]*peer(nil), peers...)
	byEstimate(sorted, nil)
	if got, want := ids(sorted), []int{2, 4, 3, 1}; !equalInts(got, want) {
		t.Errorf("order %v, want %v", got, want)
	}
	sorted = append([]*peer(nil), peers...)
	byEstimate(sorted, map[*peer]bool{peers[1]: true})
	if got, want := ids(sorted), []int{4, 3, 1, 2}; !equalInts(got, want) {
		t.Errorf("order with signer 2 benched %v, want %v", got, want)
	}
}

func equalInts(a, b []int) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

// A round that cannot reach need answers fails with the errors of the
// signers, without waiting for the timeout.
func TestRoundFailsOnceTooFewSignersAreLeft(t *testing.T) {
	pub, addrs := startSigners(t, SchemeRSA, 3, 5)
	coordinator, err := NewCoordinator(pub, addrs, Options{Policy: PolicyFirst})
	if err != nil {
		t.Fatal(err)
	}
	defer coordinator.Close()
	// Three of five signers stop answering: the persistent links break.
	for _, p := range coordinator.peers[:3] {
		p.failLinks(errors.New("test"))
		p.addrs = []string{"127.0.0.1:1"}
	}
	start := time.Now()
	_, _, err = coordinator.SignTraced(context.Background(), make([]byte, 32))
	if err == nil {
		t.Fatal("signature with two of five signers and t = 3 succeeded")
	}
	if elapsed := time.Since(start); elapsed > 5*time.Second {
		t.Errorf("failure took %v", elapsed)
	}
}

// Close stops the refill goroutines of a precomputing FROST coordinator and
// refuses later signatures.
func TestCloseStopsBackgroundWork(t *testing.T) {
	pub, addrs := startSigners(t, SchemeFrost, 2, 3)
	before := runtime.NumGoroutine()
	coordinator, err := NewCoordinator(pub, addrs, Options{Policy: PolicyFastest, Precompute: true, CommitPool: 8})
	if err != nil {
		t.Fatal(err)
	}
	message := []byte("message")
	if _, _, err := coordinator.SignTraced(context.Background(), message); err != nil {
		t.Fatal(err)
	}
	if err := coordinator.Close(); err != nil {
		t.Fatal(err)
	}
	coordinator.Close() // a second Close does nothing
	if _, _, err := coordinator.SignTraced(context.Background(), message); err == nil {
		t.Error("signature after Close succeeded")
	}
	deadline := time.Now().Add(5 * time.Second)
	for runtime.NumGoroutine() > before && time.Now().Before(deadline) {
		time.Sleep(10 * time.Millisecond)
	}
	if after := runtime.NumGoroutine(); after > before {
		t.Errorf("%d goroutines before the coordinator, %d after Close", before, after)
	}
}

// A message too long for the two-byte length of a FROST sign request is
// refused instead of being cut short.
func TestFrostRefusesOverlongMessage(t *testing.T) {
	pub, addrs := startSigners(t, SchemeFrost, 2, 3)
	coordinator, err := NewCoordinator(pub, addrs, Options{})
	if err != nil {
		t.Fatal(err)
	}
	defer coordinator.Close()
	if _, _, err := coordinator.SignTraced(context.Background(), make([]byte, maxFrostMessage+1)); err == nil {
		t.Fatal("overlong message signed")
	}
}

// A FROST sign request that is cut short or names no session is refused.
func TestFrostSignRequestIsChecked(t *testing.T) {
	if _, _, err := decodeFrostSign([]byte{0, 1}); err == nil {
		t.Error("truncated sign request accepted")
	}
	if _, _, err := decodeFrostSign(encodeFrostSign([]byte("hello"), nil)); err == nil {
		t.Error("sign request without sessions accepted")
	}
}
