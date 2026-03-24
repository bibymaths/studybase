FROM node:20-alpine

WORKDIR /workspace/apps/web

COPY packages /workspace/packages
COPY apps/web /workspace/apps/web

RUN npm install

CMD ["npm", "run", "dev"]