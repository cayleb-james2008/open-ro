import { proxy, json } from "../lib/hub.ts";

// vercel.json rewrites /api/v10/* here, so Open-Ro can point its Discord base address at this site.
const handle = (req: Request) => proxy(req, "/" + (new URL(req.url).searchParams.get("p") ?? ""));
export const GET = handle, POST = handle, PUT = handle, PATCH = handle, DELETE = handle;
export const OPTIONS = () => json(204, null);
