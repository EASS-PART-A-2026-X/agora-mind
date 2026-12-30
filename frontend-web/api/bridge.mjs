import { getCache } from "@vercel/functions";
import { createBridge } from "../server/bridge.mjs";

const cache = getCache({ namespace: "agora-public-routing-v1" });

export default {
  fetch(request) {
    return createBridge({ cache, secret: process.env.AGORA_BRIDGE_KEY })(
      request,
    );
  },
};
