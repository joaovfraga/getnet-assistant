# Getnet Agent Studio image (spec 005, research D5). Build context: the repository root, with
# studio/Dockerfile.dockerignore as the allow-list of inputs. Run through docker compose.

# --- Build stage: projection + Vite build ---
FROM node:24-alpine AS build
WORKDIR /app
# Same relative layout as the repository: the projection reads ../data/mock/merchants.json and
# the @reports alias points at ../evals/reports.
COPY data/mock/merchants.json data/mock/merchants.json
COPY evals/reports/baseline.json evals/reports/final.json evals/reports/
COPY studio/package.json studio/package-lock.json studio/
WORKDIR /app/studio
RUN npm ci
COPY studio/ ./
RUN npm run build

# --- Serve stage: static files + same-origin proxy ---
FROM nginx:alpine
COPY studio/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/studio/dist /usr/share/nginx/html
EXPOSE 80
