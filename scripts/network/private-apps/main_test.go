package main

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestBoundaries(t *testing.T) {
	for _, app := range apps {
		t.Run(app.name, func(t *testing.T) {
			public := base + ":" + app.port
			for _, v := range []struct {
				host, proto, origin string
				code                int
			}{
				{"wrong.ts.net", "https", "", 421}, {public, "http", "", 421}, {public, "https", "https://other.example", 403},
				{public, "https", "https://" + base + ":1111", 403},
			} {
				req := httptest.NewRequest("POST", "/form", nil)
				req.Header.Set("X-Forwarded-Host", v.host)
				req.Header.Set("X-Forwarded-Proto", v.proto)
				req.Header.Set("Origin", v.origin)
				w := httptest.NewRecorder()
				app.handler().ServeHTTP(w, req)
				if w.Code != v.code {
					t.Fatalf("expected %d got %d", v.code, w.Code)
				}
			}
		})
	}
}

func TestOriginRedirectAndCookies(t *testing.T) {
	var backend string
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Origin") != backend || r.Header.Get("Referer") != backend+"/docs/" ||
			r.Header.Get("Cookie") != "csrftoken=sample" || r.Header.Get("X-Forwarded-Host") != "" ||
			r.Header.Get("Tailscale-User-Login") != "" || r.Header.Get("X-Forwarded-For") != "" ||
			r.URL.RequestURI() != "/path?q=1" {
			t.Error("wrong request forwarded")
		}
		w.Header().Add("Set-Cookie", "sessionid=test; HttpOnly; Path=/")
		w.Header().Add("Set-Cookie", "unrelated=other")
		w.Header().Set("Location", backend+"/accounts/login/?next=%2Fdocs%2F")
		w.WriteHeader(302)
	}))
	defer server.Close()
	backend = server.URL
	app := application{"test", "8459", backend, "sessionid csrftoken"}
	public := fmt.Sprintf("%s:%s", base, app.port)
	req := httptest.NewRequest("POST", "/path?q=1", nil)
	for k, v := range map[string]string{"X-Forwarded-Host": public, "X-Forwarded-Proto": "https", "Origin": "https://" + public,
		"Referer": "https://" + public + "/docs/", "Cookie": "other=ignored; csrftoken=sample", "Tailscale-User-Login": "sample", "X-Forwarded-For": "192.0.2.1"} {
		req.Header.Set(k, v)
	}
	w := httptest.NewRecorder()
	app.handler().ServeHTTP(w, req)
	if w.Code != 302 || w.Header().Get("Location") != "https://"+public+"/accounts/login/?next=%2Fdocs%2F" {
		t.Error("unexpected redirect")
	}
	c := w.Result().Cookies()
	if len(c) != 1 || c[0].Name != "sessionid" || !c[0].Secure || !c[0].HttpOnly || strings.Contains(c[0].Domain, ".") {
		t.Error("cookie boundary failure")
	}
}
