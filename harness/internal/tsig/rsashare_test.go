package tsig

import (
	"bytes"
	"context"
	"crypto"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"net"
	"testing"

	trsa "github.com/cloudflare/circl/tss/rsa"
)

// goRSAVariants are the signer options that work in every build.
var goRSAVariants = []SignerOptions{
	{NoBlinding: true},
	{RSAExp: RSAExpGo, NoBlinding: true},
	{RSAExp: RSAExpGo},
}

// checkRSAShares compares the share of every variant with the share CIRCL's
// Sign gives, for every key share and several padded messages. The shares
// must agree to the byte: blinding changes how the power is computed, not
// what it is.
func checkRSAShares(t *testing.T, variants []SignerOptions) {
	t.Helper()
	pub, shares := deal(t, SchemeRSA, 3, 5)
	public, err := pub.publicKey()
	if err != nil {
		t.Fatal(err)
	}
	rsaPublic := public.(*rsa.PublicKey)
	padder := &trsa.PSSPadder{Rand: rand.Reader, Opts: pssOptions}
	var messages [][]byte
	for i := range 6 {
		digest := sha256.Sum256([]byte{byte(i)})
		padded, err := padder.Pad(rsaPublic, crypto.SHA256, digest[:])
		if err != nil {
			t.Fatal(err)
		}
		messages = append(messages, padded)
	}
	for k, share := range shares {
		reference, err := NewSigner(share)
		if err != nil {
			t.Fatal(err)
		}
		for _, opts := range variants {
			// newTunedRSASigner directly, so that the variant spelling out
			// the default is checked too; NewSignerWithOptions hands that
			// one to CIRCL.
			handle, err := newTunedRSASigner(share.Secret, rsaPublic, opts)
			if err != nil {
				t.Fatalf("%+v: %v", opts, err)
			}
			signer := &Signer{handle: handle}
			for _, padded := range messages {
				want, err := reference.handle(OpRSAShare, padded)
				if err != nil {
					t.Fatal(err)
				}
				got, err := signer.handle(OpRSAShare, padded)
				if err != nil {
					t.Fatalf("%+v: %v", opts, err)
				}
				if !bytes.Equal(got, want) {
					t.Fatalf("%+v, signer %d: share differs from CIRCL's\n got %x\nwant %x", opts, k+1, got, want)
				}
			}
		}
	}
}

func TestTunedRSASharesEqualCIRCL(t *testing.T) {
	checkRSAShares(t, goRSAVariants)
}

// checkRSASignatures runs signers with opts through a coordinator and checks
// the signatures with the standard library.
func checkRSASignatures(t *testing.T, opts SignerOptions, policy string) {
	t.Helper()
	pub, shares := deal(t, SchemeRSA, 3, 5)
	var addrs []string
	for _, share := range shares {
		signer, err := NewSignerWithOptions(share, opts)
		if err != nil {
			t.Fatal(err)
		}
		ln, err := net.Listen("tcp", "127.0.0.1:0")
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { ln.Close() })
		go signer.Serve(ln)
		addrs = append(addrs, ln.Addr().String())
	}
	coordinator, err := NewCoordinator(pub, addrs, Options{Policy: policy})
	if err != nil {
		t.Fatal(err)
	}
	public := coordinator.Public().(*rsa.PublicKey)
	for i := range 12 {
		digest := sha256.Sum256([]byte{byte(i)})
		signature, _, err := coordinator.SignTraced(context.Background(), digest[:])
		if err != nil {
			t.Fatalf("%+v: %v", opts, err)
		}
		if err := rsa.VerifyPSS(public, crypto.SHA256, digest[:], signature, pssOptions); err != nil {
			t.Fatalf("%+v: %v", opts, err)
		}
	}
}

func TestTunedRSASignaturesVerifyWithStandardLibrary(t *testing.T) {
	for _, opts := range goRSAVariants {
		for _, policy := range []string{PolicyFastest, PolicyFirst} {
			checkRSASignatures(t, opts, policy)
		}
	}
}

func TestUnknownRSAEngineIsRefused(t *testing.T) {
	_, shares := deal(t, SchemeRSA, 3, 5)
	if _, err := NewSignerWithOptions(shares[0], SignerOptions{RSAExp: "gmp"}); err == nil {
		t.Fatal("unknown engine accepted")
	}
}

// TestDefaultRSAOptionsUseCIRCL checks that the options qth-signer passes when
// none is given, -rsa-exp go with blinding, keep CIRCL's Sign, and that any
// other choice takes the tuned code.
func TestDefaultRSAOptionsUseCIRCL(t *testing.T) {
	_, shares := deal(t, SchemeRSA, 2, 3)
	for _, c := range []struct {
		opts  SignerOptions
		tuned bool
	}{
		{SignerOptions{}, false},
		{SignerOptions{RSAExp: RSAExpGo}, false},
		{SignerOptions{NoBlinding: true}, true},
		{SignerOptions{RSAExp: RSAExpGo, NoBlinding: true}, true},
	} {
		signer, err := NewSignerWithOptions(shares[0], c.opts)
		if err != nil {
			t.Fatal(err)
		}
		if signer.tunedRSA != c.tuned {
			t.Errorf("%+v: tuned %v, want %v", c.opts, signer.tunedRSA, c.tuned)
		}
	}
}
