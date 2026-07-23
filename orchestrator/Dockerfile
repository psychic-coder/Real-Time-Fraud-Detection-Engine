# Build stage: all deps + compile TypeScript -> dist/
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY tsconfig*.json nest-cli.json ./
COPY src ./src
RUN npm run build

# Test stage: reuse builder (deps + src + tsconfig), add tests, run jest
FROM builder AS test
COPY test ./test
CMD ["npm", "test"]

# Runtime stage: slim image with prod deps + compiled output only
FROM node:20-alpine AS runtime
ENV NODE_ENV=production
WORKDIR /app
COPY package*.json ./
RUN npm ci --omit=dev && npm cache clean --force
COPY --from=builder /app/dist ./dist
EXPOSE 3000
CMD ["node", "dist/main.js"]
