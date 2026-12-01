//go:build opensslexp

package tsig

/*
#cgo LDFLAGS: -lcrypto
#include <stdlib.h>
#include <openssl/bn.h>

// qth_exp holds what a signer reuses for every share: the modulus, the
// exponent 2 delta s_i and the Montgomery context of the modulus. Nothing in
// it changes after qth_exp_new, so concurrent shares may read it.
typedef struct {
	BIGNUM *n;
	BIGNUM *exp;
	BN_MONT_CTX *mont;
	int constant_time;
} qth_exp;

static qth_exp *qth_exp_new(const unsigned char *n, size_t nl, const unsigned char *e, size_t el, int constant_time) {
	qth_exp *k = calloc(1, sizeof *k);
	BN_CTX *ctx = BN_CTX_new();
	if (!k || !ctx) goto fail;
	k->n = BN_bin2bn(n, (int)nl, NULL);
	k->exp = BN_bin2bn(e, (int)el, NULL);
	k->mont = BN_MONT_CTX_new();
	k->constant_time = constant_time;
	if (!k->n || !k->exp || !k->mont || !BN_MONT_CTX_set(k->mont, k->n, ctx)) goto fail;
	if (constant_time) BN_set_flags(k->exp, BN_FLG_CONSTTIME);
	BN_CTX_free(ctx);
	return k;
fail:
	BN_CTX_free(ctx);
	if (k) { BN_free(k->n); BN_free(k->exp); BN_MONT_CTX_free(k->mont); free(k); }
	return NULL;
}

static int modexp(BIGNUM *r, const BIGNUM *a, BIGNUM *p, const qth_exp *k, BN_CTX *ctx) {
	return k->constant_time
		? BN_mod_exp_mont_consttime(r, a, p, k->n, ctx, k->mont)
		: BN_mod_exp_mont(r, a, p, k->n, ctx, k->mont);
}

// qth_exp_share writes x^exp mod n, or with rl > 0 the blinded
// x^(exp+r) * (x^r)^-1 mod n, to out and returns its length; 0 means failure.
static size_t qth_exp_share(const qth_exp *k, const unsigned char *x, size_t xl,
		const unsigned char *r, size_t rl, unsigned char *out, size_t cap) {
	size_t length = 0;
	BN_CTX *ctx = BN_CTX_new();
	BIGNUM *bx = BN_bin2bn(x, (int)xl, NULL);
	BIGNUM *res = BN_new();
	BIGNUM *br = NULL, *sum = NULL, *xr = NULL;
	if (!ctx || !bx || !res) goto done;
	if (rl == 0) {
		if (!modexp(res, bx, k->exp, k, ctx)) goto done;
	} else {
		br = BN_bin2bn(r, (int)rl, NULL);
		sum = BN_new();
		xr = BN_new();
		if (!br || !sum || !xr || !BN_add(sum, k->exp, br)) goto done;
		if (k->constant_time) BN_set_flags(sum, BN_FLG_CONSTTIME);
		if (!modexp(res, bx, sum, k, ctx)) goto done;
		if (k->constant_time) BN_set_flags(br, BN_FLG_CONSTTIME);
		if (!modexp(xr, bx, br, k, ctx)) goto done;
		if (!BN_mod_inverse(xr, xr, k->n, ctx)) goto done;
		if (!BN_mod_mul(res, res, xr, k->n, ctx)) goto done;
	}
	if ((size_t)BN_num_bytes(res) > cap) goto done;
	length = (size_t)BN_bn2bin(res, out);
	if (length == 0) { out[0] = 0; length = 1; }
done:
	BN_free(bx); BN_free(res); BN_free(br); BN_free(sum); BN_free(xr);
	BN_CTX_free(ctx);
	return length;
}
*/
import "C"

import (
	"errors"
	"math/big"
	"unsafe"
)

const opensslAvailable = true

// opensslExp computes the power of a share with OpenSSL's BIGNUM functions.
type opensslExp struct {
	k    *C.qth_exp
	size int
}

func newOpenSSLExp(n, exp *big.Int, constantTime bool) (*opensslExp, error) {
	nb, eb := n.Bytes(), exp.Bytes()
	flag := C.int(0)
	if constantTime {
		flag = 1
	}
	k := C.qth_exp_new((*C.uchar)(unsafe.Pointer(&nb[0])), C.size_t(len(nb)),
		(*C.uchar)(unsafe.Pointer(&eb[0])), C.size_t(len(eb)), flag)
	if k == nil {
		return nil, errors.New("tsig: OpenSSL could not set up the exponentiation")
	}
	return &opensslExp{k: k, size: len(nb)}, nil
}

// share returns x^exp mod n, blinded with r when r is not nil. The result
// is the same big.Int a math/big computation gives.
func (e *opensslExp) share(x, r *big.Int) (*big.Int, error) {
	xb := x.Bytes()
	if len(xb) == 0 {
		xb = []byte{0}
	}
	var rb []byte
	var rp *C.uchar
	if r != nil {
		if rb = r.Bytes(); len(rb) > 0 {
			rp = (*C.uchar)(unsafe.Pointer(&rb[0]))
		}
	}
	out := make([]byte, e.size+1)
	length := C.qth_exp_share(e.k, (*C.uchar)(unsafe.Pointer(&xb[0])), C.size_t(len(xb)),
		rp, C.size_t(len(rb)), (*C.uchar)(unsafe.Pointer(&out[0])), C.size_t(len(out)))
	if length == 0 {
		return nil, errors.New("tsig: OpenSSL exponentiation failed")
	}
	return new(big.Int).SetBytes(out[:length]), nil
}
