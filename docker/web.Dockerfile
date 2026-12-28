# Web app. The backend's address is fixed at build time (Next.js rewrites).
#   docker build -f docker/web.Dockerfile -t tartal-web .
FROM node:22-bookworm-slim AS build
RUN corepack enable
WORKDIR /app
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
COPY web/scripts scripts
RUN pnpm install --frozen-lockfile
COPY web .
ARG TARTAL_API_URL=http://api:8000
ENV TARTAL_API_URL=$TARTAL_API_URL STANDALONE=1 NEXT_TELEMETRY_DISABLED=1
RUN pnpm build

FROM node:22-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static .next/static
COPY --from=build /app/public public
COPY THIRD_PARTY_NOTICES.md LICENSE ./
USER node
EXPOSE 3000
CMD ["node", "server.js"]
