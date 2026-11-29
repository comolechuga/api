import { createApp } from "./app.js";
import { TokenVerifier } from "./auth.js";
import { loadConfig } from "./config.js";
import { FirestoreOrderStore } from "./orders.js";

const config = loadConfig();
const app = createApp(config, new TokenVerifier(config), new FirestoreOrderStore(config.firestoreDatabaseId));

app.listen(config.port, () => {
  console.log(
    JSON.stringify({
      severity: "INFO",
      message: `api listening on :${config.port}`,
      issuer: config.issuer,
      audience: config.audience,
      firestoreDatabaseId: config.firestoreDatabaseId,
    }),
  );
});
