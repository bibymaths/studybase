FROM node:20-alpine

WORKDIR /workspace

# Copy everything (so UI package is available)
COPY . .

# Install UI deps first
WORKDIR /workspace/packages/ui
RUN npm install

# Then install web deps
WORKDIR /workspace/apps/web
RUN npm install

CMD ["npm", "run", "dev"]