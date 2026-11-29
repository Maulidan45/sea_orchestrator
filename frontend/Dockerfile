# syntax=docker/dockerfile:1
# Build stage
FROM node:20-alpine AS build
WORKDIR /app
# VITE_API_URL is baked into the bundle at build time (Vite). Railway:
# set it as a build-time variable (service Variables) to the control-plane
# public URL. Local compose passes it as a build arg (see docker-compose.yml).
ARG VITE_API_URL
ENV VITE_API_URL=$VITE_API_URL
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Serve stage
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
# nginx:alpine entrypoint runs envsubst on templates; $PORT is provided by
# Railway at runtime. Fallback to 80 when PORT is not set.
ENV PORT=80
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
