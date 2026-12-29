FROM node:20-alpine

WORKDIR /workspace

# The repository is an npm workspace (apps/web + packages/ui) with one lock
# file at the root.  Build context: the repository root.
COPY package.json package-lock.json ./
COPY packages/ui/package.json packages/ui/
COPY apps/web/package.json apps/web/
RUN npm ci

COPY packages/ui packages/ui
COPY apps/web apps/web

WORKDIR /workspace/apps/web
CMD ["npm", "run", "dev"]
