/**
 * Neon Functions config — `neon deploy` isi ko padhta hai.
 *
 * ZAROORI: agar project me pehle se neon.ts hai (khatabook sync function ke liye),
 * to isko replace NA karein — purane file me sirf nayi entry add karein.
 *
 * Neon CLI `src` key nahi maanta (warning: unknown key "src") — source path
 * deploy command ke `--src` flag se jaata hai. Isliye yahan sirf naam likhe hain.
 *
 * Deploy:
 *   neon functions deploy supportanswers --src neon-functions/answer-support-questions/index.ts
 *   neon functions deploy lambdasync     --src neon-functions/sync-function/lambda-sync.ts
 */
import { defineConfig } from "@neon/config/v1";

export default defineConfig({
  functions: {
    supportanswers: {},
    // lambdasync: {},   // khatabook repo me hai — wahan se deploy hota hai
  },
});
