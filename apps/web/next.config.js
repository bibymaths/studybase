const fs = require('fs');
const path = require('path');

/**
 * The deployment's settings live in infra/.env (see infra/.env.example),
 * shared with the API.  Load the keys the web app uses, without overriding
 * values already set in the environment.
 */
function loadInfraEnv(file = path.join(__dirname, '..', '..', 'infra', '.env')) {
  if (!fs.existsSync(file)) return;
  for (const line of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const match = line.match(/^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (!match) continue;
    const [, key, raw] = match;
    if (!['API_INTERNAL_URL', 'PROJECT_NAME'].includes(key) || key in process.env) continue;
    process.env[key] = raw.replace(/^(['"])(.*)\1$/, '$2');
  }
}

loadInfraEnv();

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  swcMinify: true,
  transpilePackages: ['@studybase/ui'],
  env: {
    // Public to the browser: the project name shown in the app.
    NEXT_PUBLIC_PROJECT_NAME: process.env.PROJECT_NAME || '',
  },
};

module.exports = nextConfig;
