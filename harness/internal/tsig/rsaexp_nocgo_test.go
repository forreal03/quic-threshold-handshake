//go:build !opensslexp

package tsig

import "testing"

// Without the tag, a request for OpenSSL must fail at start, not fall back to
// math/big and report numbers of an engine that did not run.
func TestOpenSSLEngineNeedsTheBuildTag(t *testing.T) {
	_, shares := deal(t, SchemeRSA, 3, 5)
	for _, engine := range []string{RSAExpOpenSSL, RSAExpOpenSSLVarTime} {
		if _, err := NewSignerWithOptions(shares[0], SignerOptions{RSAExp: engine}); err == nil {
			t.Fatalf("%s accepted by a build without the opensslexp tag", engine)
		}
	}
}
