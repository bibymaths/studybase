// ESLint flat config (ESLint 10): Next.js's core-web-vitals rules.
import { defineConfig, globalIgnores } from 'eslint/config';
import nextVitals from 'eslint-config-next/core-web-vitals';

export default defineConfig([
  ...nextVitals,
  {
    // The React Compiler rules that came with eslint-config-next 16 flag
    // patterns in existing components (state set in effects, a ref read during
    // render in the error page's game). They work at runtime but block the
    // compiler's optimisations; they are warnings until those components are
    // rewritten, so they stay visible without failing CI.
    rules: {
      'react-hooks/set-state-in-effect': 'warn',
      'react-hooks/refs': 'warn',
      'react-hooks/immutability': 'warn',
    },
  },
  globalIgnores(['.next/**', 'out/**', 'build/**', 'next-env.d.ts']),
]);
