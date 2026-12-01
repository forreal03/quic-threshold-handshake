package tsig

import (
	"crypto"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"fmt"
	"testing"

	"github.com/bytemare/frost"
	trsa "github.com/cloudflare/circl/tss/rsa"
)

// The benchmarks split the time of one signature into the parts the
// coordinator and a signer run. Run them on one CPU, as a signer runs:
//
//	taskset -c 28 go test -run '^$' -bench . ./internal/tsig
//	taskset -c 28 go test -tags opensslexp -run '^$' -bench . ./internal/tsig

// rsaBenchVariants lists the signer options of BenchmarkRSAShare; the build
// tag opensslexp adds the OpenSSL ones.
var rsaBenchVariants = []struct {
	name string
	opts SignerOptions
}{
	{"circl-blinded", SignerOptions{}},
	{"circl-unblinded", SignerOptions{NoBlinding: true}},
}

func rsaBenchSetup(b *testing.B, threshold, signers int) (*Public, []*Share, *rsa.PublicKey, []byte) {
	b.Helper()
	pub, shares, _, err := Deal(SchemeRSA, threshold, signers)
	if err != nil {
		b.Fatal(err)
	}
	public, err := pub.publicKey()
	if err != nil {
		b.Fatal(err)
	}
	digest := sha256.Sum256([]byte("TLS 1.3, server CertificateVerify"))
	padder := &trsa.PSSPadder{Rand: rand.Reader, Opts: pssOptions}
	padded, err := padder.Pad(public.(*rsa.PublicKey), crypto.SHA256, digest[:])
	if err != nil {
		b.Fatal(err)
	}
	return pub, shares, public.(*rsa.PublicKey), padded
}

// BenchmarkRSAShare is the work of one signer for one signature.
func BenchmarkRSAShare(b *testing.B) {
	_, shares, _, padded := rsaBenchSetup(b, 3, 9)
	for _, v := range rsaBenchVariants {
		b.Run(v.name, func(b *testing.B) {
			signer, err := NewSignerWithOptions(shares[0], v.opts)
			if err != nil {
				b.Fatal(err)
			}
			for b.Loop() {
				if _, err := signer.handle(OpRSAShare, padded); err != nil {
					b.Fatal(err)
				}
			}
		})
	}
}

// BenchmarkRSACoordinator times what the coordinator does around the shares.
func BenchmarkRSACoordinator(b *testing.B) {
	pub, shares, public, padded := rsaBenchSetup(b, 3, 9)
	var encoded [][]byte
	for _, share := range shares[:3] {
		signer, err := NewSigner(share)
		if err != nil {
			b.Fatal(err)
		}
		out, err := signer.handle(OpRSAShare, padded)
		if err != nil {
			b.Fatal(err)
		}
		encoded = append(encoded, out)
	}
	decode := func() []trsa.SignShare {
		out := make([]trsa.SignShare, len(encoded))
		for i := range out {
			if err := out[i].UnmarshalBinary(encoded[i]); err != nil {
				b.Fatal(err)
			}
		}
		return out
	}
	digest := sha256.Sum256([]byte("TLS 1.3, server CertificateVerify"))
	b.Run("pad", func(b *testing.B) {
		padder := &trsa.PSSPadder{Rand: rand.Reader, Opts: pssOptions}
		for b.Loop() {
			if _, err := padder.Pad(public, crypto.SHA256, digest[:]); err != nil {
				b.Fatal(err)
			}
		}
	})
	b.Run("decode-shares", func(b *testing.B) {
		for b.Loop() {
			decode()
		}
	})
	b.Run("combine", func(b *testing.B) {
		parsed := decode()
		for b.Loop() {
			if _, err := trsa.CombineSignShares(public, uint(pub.Signers), uint(pub.Threshold), parsed, padded); err != nil {
				b.Fatal(err)
			}
		}
	})
	b.Run("verify", func(b *testing.B) {
		signature, err := trsa.CombineSignShares(public, uint(pub.Signers), uint(pub.Threshold), decode(), padded)
		if err != nil {
			b.Fatal(err)
		}
		for b.Loop() {
			if err := rsa.VerifyPSS(public, crypto.SHA256, digest[:], signature, pssOptions); err != nil {
				b.Fatal(err)
			}
		}
	})
}

// BenchmarkFrost times the parts of one FROST signature with precomputed
// commitments: the share of one signer, the aggregation and the check.
func BenchmarkFrost(b *testing.B) {
	for _, threshold := range []int{3} {
		pub, shares, _, err := Deal(SchemeFrost, threshold, 9)
		if err != nil {
			b.Fatal(err)
		}
		conf, err := pub.frostConfig()
		if err != nil {
			b.Fatal(err)
		}
		var signers []*Signer
		for _, share := range shares[:threshold] {
			signer, err := NewSigner(share)
			if err != nil {
				b.Fatal(err)
			}
			signers = append(signers, signer)
		}
		message := []byte("TLS 1.3, server CertificateVerify")
		// session makes one commitment list and the sign request for it.
		session := func() ([]byte, frost.CommitmentList) {
			list := make(frost.CommitmentList, 0, threshold)
			for _, signer := range signers {
				out, err := signer.handle(OpFrostCommit, []byte{0, 1})
				if err != nil {
					b.Fatal(err)
				}
				commitment := new(frost.Commitment)
				if err := commitment.Decode(out); err != nil {
					b.Fatal(err)
				}
				list = append(list, commitment)
			}
			list.Sort()
			return encodeFrostSign(message, []frost.CommitmentList{list}), list
		}
		b.Run(fmt.Sprintf("t%d/commit", threshold), func(b *testing.B) {
			for b.Loop() {
				if _, err := signers[0].handle(OpFrostCommit, []byte{0, 1}); err != nil {
					b.Fatal(err)
				}
			}
		})
		b.Run(fmt.Sprintf("t%d/share", threshold), func(b *testing.B) {
			for b.Loop() {
				b.StopTimer()
				request, _ := session()
				b.StartTimer()
				if _, err := signers[0].handle(OpFrostSign, request); err != nil {
					b.Fatal(err)
				}
			}
		})
		b.Run(fmt.Sprintf("t%d/aggregate", threshold), func(b *testing.B) {
			for b.Loop() {
				b.StopTimer()
				request, list := session()
				var received []*frost.SignatureShare
				for _, signer := range signers {
					out, err := signer.handle(OpFrostSign, request)
					if err != nil {
						b.Fatal(err)
					}
					got, err := decodeShares(out, 1)
					if err != nil {
						b.Fatal(err)
					}
					received = append(received, got...)
				}
				b.StartTimer()
				frostMu.Lock()
				_, err := conf.AggregateSignatures(message, received, list, false)
				frostMu.Unlock()
				if err != nil {
					b.Fatal(err)
				}
			}
		})
		b.Run(fmt.Sprintf("t%d/verify", threshold), func(b *testing.B) {
			request, list := session()
			var received []*frost.SignatureShare
			for _, signer := range signers {
				out, _ := signer.handle(OpFrostSign, request)
				got, _ := decodeShares(out, 1)
				received = append(received, got...)
			}
			signature, err := conf.AggregateSignatures(message, received, list, false)
			if err != nil {
				b.Fatal(err)
			}
			public, _ := pub.publicKey()
			encoded := append(signature.R.Encode(), signature.Z.Encode()...)
			for b.Loop() {
				if !ed25519.Verify(public.(ed25519.PublicKey), message, encoded) {
					b.Fatal("rejected")
				}
			}
		})
	}
}
