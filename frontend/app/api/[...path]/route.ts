import type { NextRequest } from "next/server";

const MAX_BODY = 26 * 1024 * 1024;

// 브라우저는 같은 도메인만 부르고 백엔드는 밖으로 열지 않는다. 주소를 실행 시점에 읽으려고 rewrites 대신 쓴다.
async function proxy(req: NextRequest) {
  const post = req.method === "POST";
  if (post) {
    // 다른 사이트의 폼이 결재나 업로드를 대신 보내지 못하게 한다
    const origin = req.headers.get("origin");
    const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
    if (origin && new URL(origin).host !== host) return Response.json({ detail: "허용되지 않은 요청입니다." }, { status: 403 });
    if (Number(req.headers.get("content-length") ?? 0) > MAX_BODY) {
      return Response.json({ detail: "파일은 25MB 이하로 업로드해 주세요." }, { status: 413 });
    }
  }
  const base = process.env.API_URL ?? "http://localhost:8000";
  try {
    const res = await fetch(`${base}${req.nextUrl.pathname}${req.nextUrl.search}`, {
      method: req.method,
      headers: { "content-type": req.headers.get("content-type") ?? "application/json" },
      body: post ? req.body : undefined,
      cache: "no-store",
      ...(post && { duplex: "half" }),
    } as RequestInit);
    const headers = new Headers({ "content-type": res.headers.get("content-type") ?? "application/json" });
    const cache = res.headers.get("cache-control");
    if (cache) headers.set("cache-control", cache);
    return new Response(res.body, { status: res.status, headers });
  } catch {
    return Response.json({ detail: "검사 서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요." }, { status: 502 });
  }
}

export { proxy as GET, proxy as POST };
