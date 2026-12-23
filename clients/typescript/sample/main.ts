import { OathClient } from "../src/index.js";
import { createApp } from "./app.js";

const origin = process.env.OATH_ORIGIN ?? "http://localhost:8787";
const client = new OathClient({ origin, endpoint: process.env.OATH_ENDPOINT ?? origin });
createApp(client).listen(8788, "127.0.0.1", () => {
  console.log("Private notes API listening at http://localhost:8788/api/notes");
});
