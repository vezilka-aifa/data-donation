# syntax=docker/dockerfile:1.6
# ---- builder stage --------------------------------------------------------
# We do install + build in one stage so a partial npm ci can't ship a broken
# node_modules forward to the build step. Also keeps the layer cache simpler.
FROM node:20.20.2-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293 AS builder
WORKDIR /app

ENV NPM_CONFIG_AUDIT=false \
    NPM_CONFIG_FUND=false \
    NPM_CONFIG_FETCH_RETRIES=5 \
    NPM_CONFIG_FETCH_RETRY_MINTIMEOUT=20000 \
    NPM_CONFIG_FETCH_RETRY_MAXTIMEOUT=120000

COPY package.json package-lock.json ./
RUN npm ci --prefer-offline

COPY . ./

# Empty NEXT_PUBLIC_API_URL ⇒ frontend uses same-origin relative URLs and
# nginx proxies /api/ to the backend container. Override via build arg if
# the FE needs to talk to a backend on a different host.
ARG NEXT_PUBLIC_API_URL=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# NEXT_PUBLIC_* env vars are inlined into the JS bundle by `next build` only
# if they are present in the process environment at build time. We accept
# them as build args (passed by docker-compose from the host .env) and
# re-export as ENV so `npm run build` picks them up.
ARG NEXT_PUBLIC_GOOGLE_CLIENT_ID=""
ENV NEXT_PUBLIC_GOOGLE_CLIENT_ID=$NEXT_PUBLIC_GOOGLE_CLIENT_ID
ARG NEXT_PUBLIC_FACEBOOK_APP_ID=""
ENV NEXT_PUBLIC_FACEBOOK_APP_ID=$NEXT_PUBLIC_FACEBOOK_APP_ID
ARG NEXT_PUBLIC_RECAPTCHA_SITE_KEY=""
ENV NEXT_PUBLIC_RECAPTCHA_SITE_KEY=$NEXT_PUBLIC_RECAPTCHA_SITE_KEY

# Release feature gates (lib/featureFlags.js). Empty/unset ⇒ feature hidden;
# only the literal "true" enables it. The /ocr and /check-text flows ship
# hidden at launch - set to "true" + rebuild to re-enable.
ARG NEXT_PUBLIC_OCR_ENABLED=""
ENV NEXT_PUBLIC_OCR_ENABLED=$NEXT_PUBLIC_OCR_ENABLED
ARG NEXT_PUBLIC_CHECK_TEXT_ENABLED=""
ENV NEXT_PUBLIC_CHECK_TEXT_ENABLED=$NEXT_PUBLIC_CHECK_TEXT_ENABLED
ARG NEXT_PUBLIC_ENABLE_ENGLISH_UI=""
ENV NEXT_PUBLIC_ENABLE_ENGLISH_UI=$NEXT_PUBLIC_ENABLE_ENGLISH_UI

RUN npm run build

# ---- runtime stage --------------------------------------------------------
FROM node:20.20.2-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293 AS runner
WORKDIR /app
ENV NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0

RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000
# #198 - give compose a liveness signal. BusyBox wget ships with the
# alpine base image; -q -O- discards the body and -T 5 caps the probe
# at 5s. start-period covers next standalone server warm-up.
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
    CMD wget -q -T 5 -O- http://127.0.0.1:3000/ >/dev/null || exit 1
CMD ["node", "server.js"]
