FROM node:24-bookworm-slim
WORKDIR /opt/engine
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
ENV PATH=/opt/engine/node_modules/.bin:$PATH
USER node
WORKDIR /work
CMD ["sleep","180"]
