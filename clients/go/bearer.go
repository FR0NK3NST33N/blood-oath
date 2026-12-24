package oath

import (
	"context"
	"net/http"
	"strings"
)

type accessKey struct{}

// AccessFromContext returns the claims installed by RequireAccess.
func AccessFromContext(ctx context.Context) (AccessClaims, bool) {
	claims, ok := ctx.Value(accessKey{}).(AccessClaims)
	return claims, ok
}

// RequireAccess authenticates one JWT bearer credential independently of session cookies.
func (v *AccessVerifier) RequireAccess(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		values := r.Header.Values("Authorization")
		if len(values) == 1 {
			scheme, token, ok := strings.Cut(values[0], " ")
			if ok && strings.EqualFold(scheme, "Bearer") {
				if claims, valid := v.Verify(token); valid {
					next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), accessKey{}, claims)))
					return
				}
			}
		}
		w.Header().Set("WWW-Authenticate", "Bearer")
		w.WriteHeader(http.StatusUnauthorized)
	})
}
