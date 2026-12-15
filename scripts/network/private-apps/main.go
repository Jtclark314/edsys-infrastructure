// Private, fixed-origin HTTP bridges for the local Tailscale Serve daemon.
// Only the five systemd-owned Unix sockets below are opened. No TCP listeners.
package main

import (
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"
)

type application struct {
	name, port, upstream, cookieNames string
}

const base = "9950x.taile832fe.ts.net"
const directory = "/run/edsys-private-apps"

var apps = []application{
	{"home-assistant", "8459", "http://192.168.50.75", "hass_ingress ingress_session"},
	{"paperless", "8460", "http://192.168.50.78:8010", "csrftoken sessionid django_language"},
	{"music-assistant", "8461", "http://192.168.50.75:8095", ""},
	{"overseerr", "8462", "http://192.168.50.201:5055", "connect.sid"},
	{"grafana", "8463", "http://192.168.50.76:3000", "grafana_session grafana_session_expiry redirect_to oauth_state oauth_code_verifier"},
}

func (app application) handler() http.Handler {
	publicHost := net.JoinHostPort(base, app.port)
	outside := "https://" + publicHost
	inside, err := url.Parse(app.upstream)
	if err != nil {
		panic(err)
	}
	allowed := map[string]bool{}
	for _, key := range strings.Fields(app.cookieNames) {
		allowed[key] = true
	}
	proxy := &httputil.ReverseProxy{
		// Prevent URLs, authorization details or cookies from appearing in the journal.
		ErrorLog: log.New(io.Discard, "", 0),
		Transport: &http.Transport{DialContext: (&net.Dialer{Timeout: 8 * time.Second, KeepAlive: 30 * time.Second}).DialContext,
			IdleConnTimeout: 85 * time.Second, ResponseHeaderTimeout: 120 * time.Second},
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(inside)
			h := p.Out.Header
			// No Tailscale identity headers or proxy trust settings go to the LAN.
			for k := range h {
				lower := strings.ToLower(k)
				if strings.HasPrefix(lower, "tailscale-") || strings.HasPrefix(lower, "x-forwarded-") ||
					lower == "forwarded" || lower == "x-real-ip" || lower == "x-remote-user" || lower == "remote-user" ||
					lower == "x-webauth-user" || lower == "x-auth-request-user" {
					h.Del(k)
				}
			}
			// Send only the cookies for this app, even though the browser shares a DNS name.
			h.Del("Cookie")
			for _, c := range p.In.Cookies() {
				if allowed[c.Name] {
					p.Out.AddCookie(c)
				}
			}
			if h.Get("Origin") == outside {
				h.Set("Origin", app.upstream)
			}
			ref := h.Get("Referer")
			if strings.HasPrefix(ref, outside+"/") {
				h.Set("Referer", app.upstream+strings.TrimPrefix(ref, outside))
			} else {
				h.Del("Referer")
			}
		},
		ModifyResponse: func(resp *http.Response) error {
			if loc, err := url.Parse(resp.Header.Get("Location")); err == nil && loc.Host == inside.Host {
				loc.Host = publicHost
				loc.Scheme = "https"
				resp.Header.Set("Location", loc.String())
			}
			cookies := resp.Cookies()
			resp.Header.Del("Set-Cookie")
			for _, c := range cookies {
				if !allowed[c.Name] {
					continue
				}
				c.Domain = ""
				c.Secure = true
				resp.Header.Add("Set-Cookie", c.String())
			}
			return nil
		},
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		matches := func(k, v string) bool { values := r.Header.Values(k); return len(values) == 1 && values[0] == v }
		if !matches("X-Forwarded-Host", publicHost) || !matches("X-Forwarded-Proto", "https") {
			http.Error(w, "Use this application's private HTTPS URL.", http.StatusMisdirectedRequest)
			return
		}
		// Check the browser origin on the outside before translating it for the application.
		if len(r.Header.Values("Origin")) > 0 && !matches("Origin", outside) {
			http.Error(w, "Open this application directly.", http.StatusForbidden)
			return
		}
		if r.Method == http.MethodConnect || r.URL.IsAbs() || r.URL.Host != "" {
			http.Error(w, "Invalid request target.", http.StatusBadRequest)
			return
		}
		proxy.ServeHTTP(w, r)
	})
}

func serve(app application) error {
	path := filepath.Join(directory, app.name+".sock")
	if info, err := os.Lstat(path); err == nil && info.Mode()&os.ModeSocket != 0 {
		if err := os.Remove(path); err != nil {
			return err
		}
	} else if err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	l, err := net.Listen("unix", path)
	if err != nil {
		return err
	}
	defer l.Close()
	srv := &http.Server{Handler: app.handler(), ReadHeaderTimeout: 12 * time.Second, IdleTimeout: 90 * time.Second, MaxHeaderBytes: 64 << 10, ErrorLog: log.New(io.Discard, "", 0)}
	return srv.Serve(l)
}

func main() {
	failed := make(chan error, len(apps))
	for _, app := range apps {
		go func(a application) { failed <- fmt.Errorf("%s: %w", a.name, serve(a)) }(app)
	}
	log.Fatal(<-failed)
}
