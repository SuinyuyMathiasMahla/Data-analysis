/** Same-origin proxy to the FastAPI backend so the httpOnly auth cookie "just works". */
const BACKEND = process.env.BACKEND_URL || "http://127.0.0.1:8000";
export default {
  reactStrictMode: true,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
  },
};
