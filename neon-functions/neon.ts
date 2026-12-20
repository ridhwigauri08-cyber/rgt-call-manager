/**
 * Neon Functions config — `neon deploy` isi ko padhta hai.
 * (Project root me rakhein, ya jahan .neon file hai.)
 */
import { defineConfig } from "@neon/config/v1";

export default defineConfig({
  functions: {
    "answer-support-questions": {
      src: "neon-functions/answer-support-questions/index.ts",
    },
  },
});
