//go:build opensslexp

package tsig

import "testing"

var opensslRSAVariants = []SignerOptions{
	{RSAExp: RSAExpOpenSSL},
	{RSAExp: RSAExpOpenSSL, NoBlinding: true},
	{RSAExp: RSAExpOpenSSLVarTime},
	{RSAExp: RSAExpOpenSSLVarTime, NoBlinding: true},
}

func TestOpenSSLRSASharesEqualCIRCL(t *testing.T) {
	checkRSAShares(t, opensslRSAVariants)
}

func TestOpenSSLRSASignaturesVerifyWithStandardLibrary(t *testing.T) {
	for _, opts := range opensslRSAVariants {
		for _, policy := range []string{PolicyFastest, PolicyFirst} {
			checkRSASignatures(t, opts, policy)
		}
	}
}

func init() {
	for _, v := range []struct {
		name string
		opts SignerOptions
	}{
		{"openssl-blinded", SignerOptions{RSAExp: RSAExpOpenSSL}},
		{"openssl-unblinded", SignerOptions{RSAExp: RSAExpOpenSSL, NoBlinding: true}},
		{"openssl-vartime-blinded", SignerOptions{RSAExp: RSAExpOpenSSLVarTime}},
		{"openssl-vartime-unblinded", SignerOptions{RSAExp: RSAExpOpenSSLVarTime, NoBlinding: true}},
	} {
		rsaBenchVariants = append(rsaBenchVariants, v)
	}
}
