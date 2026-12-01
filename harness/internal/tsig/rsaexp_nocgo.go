//go:build !opensslexp

package tsig

import (
	"errors"
	"math/big"
)

// opensslAvailable reports whether this binary can use OpenSSL for the power
// of a threshold RSA share. It needs cgo and the build tag opensslexp.
const opensslAvailable = false

type opensslExp struct{}

func newOpenSSLExp(n, exp *big.Int, constantTime bool) (*opensslExp, error) {
	return nil, errors.New("tsig: this binary was built without the opensslexp tag")
}

func (*opensslExp) share(x, r *big.Int) (*big.Int, error) {
	return nil, errors.New("tsig: this binary was built without the opensslexp tag")
}
