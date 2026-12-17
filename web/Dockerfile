FROM node:24-bookworm-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY app ./app
COPY next.config.mjs ./
ARG DOC_API_ORIGIN=http://api:8783
ENV DOC_API_ORIGIN=$DOC_API_ORIGIN
RUN npm run build && cp -a .next/static .next/standalone/.next/
FROM node:24-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000 NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /app/.next/standalone ./
USER node
CMD ["node","server.js"]
