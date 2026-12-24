package main

import (
	"encoding/json"
	oath "github.com/FR0NK3NST33N/blood-oath/clients/go"
	"log"
	"net/http"
	"os"
	"time"
)

func main() {
	client, err := oath.NewClient(oath.Config{Origin: os.Getenv("OATH_ORIGIN"), Endpoint: os.Getenv("OATH_ENDPOINT")})
	if err != nil {
		log.Fatal(err)
	}
	mux := http.NewServeMux()
	mux.Handle("GET /me", client.RequireSession(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		session, _ := oath.FromContext(r.Context())
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(session.User)
	})))
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}
	server := http.Server{Addr: "127.0.0.1:" + port, Handler: mux, ReadHeaderTimeout: 5 * time.Second}
	log.Fatal(server.ListenAndServe())
}
