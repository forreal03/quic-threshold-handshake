package tsig

import (
	"crypto/rand"
	"crypto/rsa"
	"encoding/binary"
	"errors"
	"fmt"
	"math/big"
)

// Engines that compute the power of a threshold RSA signature share.
const (
	// RSAExpGo is the power of math/big, which CIRCL uses. It is the default.
	RSAExpGo = "go"
	// RSAExpOpenSSL is OpenSSL's BN_mod_exp_mont_consttime. The binary needs
	// the build tag opensslexp.
	RSAExpOpenSSL = "openssl"
	// RSAExpOpenSSLVarTime is OpenSSL's BN_mod_exp_mont, whose running time
	// depends on the exponent. The binary needs the build tag opensslexp.
	RSAExpOpenSSLVarTime = "openssl-vartime"
)

// SignerOptions changes how a threshold RSA signer computes a share. The zero
// value is the behaviour of NewSigner: CIRCL's Sign with blinding. Every
// combination returns the same share, byte for byte; only the time and the
// side-channel exposure differ.
type SignerOptions struct {
	// NoBlinding computes x^(2 delta s_i) directly. CIRCL's blinded Sign
	// computes x^(2 delta s_i + r) and x^r for a random r < N and divides.
	NoBlinding bool
	// RSAExp selects the engine of the power. Empty means RSAExpGo.
	RSAExp string
}

// tuned reports whether opts asks for anything other than CIRCL's blinded
// Sign. RSAExpGo with blinding is that default spelled out, which is what
// qth-signer passes when no option is given, so it stays on CIRCL's code.
func (o SignerOptions) tuned() bool {
	return o.NoBlinding || (o.RSAExp != "" && o.RSAExp != RSAExpGo)
}

func (o SignerOptions) engine() (string, error) {
	switch o.RSAExp {
	case "", RSAExpGo:
		return RSAExpGo, nil
	case RSAExpOpenSSL, RSAExpOpenSSLVarTime:
		if !opensslAvailable {
			return "", errors.New("tsig: this binary was built without the opensslexp tag")
		}
		return o.RSAExp, nil
	}
	return "", fmt.Errorf("tsig: unknown RSA exponentiation engine %q", o.RSAExp)
}

// rsaExponent is the part of a serialized trsa.KeyShare that a share needs.
type rsaExponent struct {
	players, threshold, index uint16
	// exp is 2 * players! * s_i.
	exp *big.Int
}

// parseRSAKeyShare reads the encoding of trsa.KeyShare.MarshalBinary:
// players, threshold, index, len(s_i), s_i, then an optional cached 2 delta
// s_i, all big-endian. The cached value is recomputed, not trusted.
func parseRSAKeyShare(data []byte) (rsaExponent, error) {
	short := errors.New("tsig: truncated RSA key share")
	if len(data) < 8 {
		return rsaExponent{}, short
	}
	out := rsaExponent{
		players:   binary.BigEndian.Uint16(data[0:2]),
		threshold: binary.BigEndian.Uint16(data[2:4]),
		index:     binary.BigEndian.Uint16(data[4:6]),
	}
	size := int(binary.BigEndian.Uint16(data[6:8]))
	if size == 0 || len(data) < 8+size {
		return rsaExponent{}, short
	}
	si := new(big.Int).SetBytes(data[8 : 8+size])
	delta := new(big.Int).MulRange(1, int64(out.players))
	out.exp = delta.Lsh(delta, 1).Mul(delta, si)
	return out, nil
}

// encodeRSAShare is the encoding of trsa.SignShare.MarshalBinary.
func encodeRSAShare(k rsaExponent, xi *big.Int) []byte {
	bytes := xi.Bytes()
	if len(bytes) == 0 {
		bytes = []byte{0}
	}
	out := make([]byte, 0, 8+len(bytes))
	out = binary.BigEndian.AppendUint16(out, k.players)
	out = binary.BigEndian.AppendUint16(out, k.threshold)
	out = binary.BigEndian.AppendUint16(out, k.index)
	out = binary.BigEndian.AppendUint16(out, uint16(len(bytes)))
	return append(out, bytes...)
}

// newTunedRSASigner builds the handler of a threshold RSA signer for options
// other than the default. With RSAExpGo and blinding it computes what CIRCL's
// Sign computes, in the same way; the tests use that to check goShare.
func newTunedRSASigner(secret []byte, public *rsa.PublicKey, opts SignerOptions) (func(Op, []byte) ([]byte, error), error) {
	engine, err := opts.engine()
	if err != nil {
		return nil, err
	}
	key, err := parseRSAKeyShare(secret)
	if err != nil {
		return nil, err
	}
	var power func(x, r *big.Int) (*big.Int, error)
	switch engine {
	case RSAExpGo:
		power = func(x, r *big.Int) (*big.Int, error) { return goShare(x, key.exp, r, public.N) }
	default:
		exp, err := newOpenSSLExp(public.N, key.exp, engine == RSAExpOpenSSL)
		if err != nil {
			return nil, err
		}
		power = exp.share
	}
	return func(op Op, payload []byte) ([]byte, error) {
		if op != OpRSAShare {
			return nil, errUnsupportedOp(op)
		}
		x := new(big.Int).SetBytes(payload)
		var r *big.Int
		if !opts.NoBlinding {
			if r, err = rand.Int(rand.Reader, public.N); err != nil {
				return nil, errors.New("tsig: unable to get random value for blinding")
			}
		}
		xi, err := power(x, r)
		if err != nil {
			return nil, err
		}
		return encodeRSAShare(key, xi), nil
	}, nil
}

// goShare computes x^exp mod n with math/big. A non-nil r blinds it as CIRCL
// does: x^(exp+r) * (x^r)^-1.
func goShare(x, exp, r, n *big.Int) (*big.Int, error) {
	if r == nil {
		return new(big.Int).Exp(x, exp, n), nil
	}
	blinded := new(big.Int).Exp(x, new(big.Int).Add(exp, r), n)
	xr := new(big.Int).Exp(x, r, n)
	if xr.ModInverse(xr, n) == nil {
		return nil, errors.New("tsig: no mod inverse")
	}
	return blinded.Mul(blinded, xr).Mod(blinded, n), nil
}
