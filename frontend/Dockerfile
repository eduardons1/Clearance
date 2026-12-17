FROM node:22-slim AS build
RUN npm install -g pnpm@12.29.0
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN NEXT_STANDALONE=1 API_URL=http://api:8000 pnpm build

# Standalone output carries only the server and the modules it uses
FROM node:22-slim
WORKDIR /app
# server.js binds to HOSTNAME, which Docker sets to the container id
ENV NODE_ENV=production HOSTNAME=0.0.0.0
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
