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
