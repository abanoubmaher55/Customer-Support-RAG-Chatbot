import { NextResponse, type NextRequest } from "next/server";

/*
 * One codebase, two apps. APP_VARIANT picks which one this server is:
 *   client (default) - the customer chat; /admin does not exist here.
 *   admin            - the admin console; every other path goes to /admin.
 * Note: this separates the views, it is not authentication.
 */
export function proxy(request: NextRequest) {
  const variant = process.env.APP_VARIANT === "admin" ? "admin" : "client";
  const { pathname } = request.nextUrl;
  const isAdminPath = pathname === "/admin" || pathname.startsWith("/admin/");

  if (variant === "admin" && !isAdminPath) {
    return NextResponse.redirect(new URL("/admin", request.url));
  }

  if (variant === "client" && isAdminPath) {
    return NextResponse.rewrite(new URL("/404", request.url));
  }

  return NextResponse.next();
}

export const config = {
  // Pages only: skip Next internals and files with an extension.
  matcher: ["/((?!_next/|.*\\..*).*)"],
};
