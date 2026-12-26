# Grounds frontend: Next.js (standalone output). The browser talks only to this server; /api/* is forwarded
# to the backend named by BACKEND_INTERNAL_URL at run time.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0 \
    BACKEND_INTERNAL_URL=http://backend:8000
RUN addgroup -S grounds && adduser -S grounds -G grounds
COPY --from=build --chown=grounds:grounds /app/.next/standalone ./
COPY --from=build --chown=grounds:grounds /app/.next/static ./.next/static
USER grounds
EXPOSE 3000
CMD ["node", "server.js"]
