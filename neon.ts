/**
 * Neon Functions config — `neon deploy` isi ko padhta hai.
 *
 * ZAROORI: agar project me pehle se neon.ts hai (khatabook sync function ke liye),
 * to isko replace NA karein — purane file me sirf "answer-support-questions" wali
 * entry add karein. Replace karne se sync function deploy se gayab ho jata hai.
 *
 * Neeche dono functions ka merged example hai.
 */
import { defineConfig } from "@neon/config/v1";

export default defineConfig({
  functions: {
    // naya — support chat answer engine
    "supportanswers": {
      src: "neon-functions/answer-support-questions/index.ts",
    },

    // purana — khatabook/lambda sync (apne repo ka path yahan rakhein)
    // "lambdasync": { src: "functions/lambda-sync.ts" },
  },
});
