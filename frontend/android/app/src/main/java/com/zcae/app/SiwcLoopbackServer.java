package com.zcae.app;

import android.net.Uri;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;

/**
 * Ephemeral on-device loopback HTTP server bound strictly to 127.0.0.1
 * for official OpenAI open-source Sign in with ChatGPT OAuth callbacks.
 *
 * Shuts down immediately after handling one /auth/callback request or timeout.
 */
public class SiwcLoopbackServer {
    public interface CallbackListener {
        void onCallback(String code, String state, String clientId, String error, String errorDescription);
        void onTimeoutOrError(String message);
    }

    private ServerSocket serverSocket;
    private volatile boolean stopped = false;

    public int start() throws Exception {
        InetAddress loopback = InetAddress.getByName("127.0.0.1");
        try {
            serverSocket = new ServerSocket(1455, 4, loopback);
        } catch (Exception busy) {
            serverSocket = new ServerSocket(0, 4, loopback);
        }
        serverSocket.setSoTimeout(300_000); // 5-minute max consent window
        return serverSocket.getLocalPort();
    }

    public String getCallbackUrl() {
        if (serverSocket == null) return null;
        return "http://127.0.0.1:" + serverSocket.getLocalPort() + "/auth/callback";
    }

    public void listenAsync(CallbackListener listener) {
        new Thread(() -> {
            try {
                while (!stopped && serverSocket != null && !serverSocket.isClosed()) {
                    Socket client = serverSocket.accept();
                    try {
                        client.setSoTimeout(5000);
                        BufferedReader in = new BufferedReader(
                                new InputStreamReader(client.getInputStream(), StandardCharsets.UTF_8)
                        );
                        String requestLine = in.readLine();
                        if (requestLine == null || !requestLine.startsWith("GET ")) {
                            writeResponse(client, 400, "Bad Request", "Invalid callback request.", false);
                            continue;
                        }
                        String[] parts = requestLine.split(" ");
                        if (parts.length < 2) {
                            writeResponse(client, 400, "Bad Request", "Malformed request.", false);
                            continue;
                        }
                        Uri uri = Uri.parse("http://127.0.0.1" + parts[1]);
                        if (!"/auth/callback".equals(uri.getPath())) {
                            writeResponse(client, 404, "Not Found", "Unknown path.", false);
                            continue;
                        }

                        String code = uri.getQueryParameter("code");
                        String state = uri.getQueryParameter("state");
                        String clientId = uri.getQueryParameter("client_id");
                        String error = uri.getQueryParameter("error");
                        String errorDesc = uri.getQueryParameter("error_description");

                        boolean ok = (error == null || error.isEmpty()) && code != null && !code.isEmpty();
                        writeResponse(
                                client,
                                ok ? 200 : 400,
                                ok ? "Connected to ZCAE" : "Sign-in incomplete",
                                ok
                                        ? "Authorization received. Returning to ZCAE — you can close this tab."
                                        : ("Authorization failed: " + (errorDesc != null ? errorDesc : (error != null ? error : "no code received"))),
                                ok
                        );
                        listener.onCallback(code, state, clientId, error, errorDesc);
                        break;
                    } finally {
                        try {
                            client.close();
                        } catch (Exception ignored) {
                            // ignore
                        }
                    }
                }
            } catch (SocketTimeoutException e) {
                if (!stopped) listener.onTimeoutOrError("Authorization timed out. Please try again.");
            } catch (Exception e) {
                if (!stopped) listener.onTimeoutOrError(e.getMessage() != null ? e.getMessage() : "Loopback error");
            } finally {
                stop();
            }
        }, "zcae-siwc-loopback").start();
    }

    private void writeResponse(Socket client, int status, String title, String msg, boolean ok) {
        try {
            String color = ok ? "#16a34a" : "#dc2626";
            String safeTitle = escapeHtml(title);
            String safeMsg = escapeHtml(msg);
            String html = "<!doctype html><html><head><meta charset='utf-8'/>"
                    + "<meta name='viewport' content='width=device-width,initial-scale=1'/>"
                    + "<title>" + safeTitle + "</title>"
                    + "<style>body{font-family:system-ui,-apple-system,sans-serif;background:#f3f6ff;color:#0f172a;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:24px;}"
                    + ".card{max-width:420px;background:#fff;border:1px solid #e2e8f0;border-radius:20px;padding:28px;text-align:center;box-shadow:0 10px 30px rgba(15,23,42,.08);}"
                    + ".badge{display:inline-block;padding:6px 14px;border-radius:999px;font-size:12px;font-weight:700;background:" + color + "18;color:" + color + ";margin-bottom:14px;}"
                    + "h1{font-size:20px;margin:0 0 10px;}p{font-size:14px;color:#475569;line-height:1.5;margin:0;}</style></head>"
                    + "<body><div class='card'><div class='badge'>" + (ok ? "Success" : "Action needed") + "</div>"
                    + "<h1>" + safeTitle + "</h1><p>" + safeMsg + "</p></div></body></html>";
            byte[] body = html.getBytes(StandardCharsets.UTF_8);
            String header = "HTTP/1.1 " + status + (ok ? " OK" : " Bad Request") + "\r\n"
                    + "Content-Type: text/html; charset=utf-8\r\n"
                    + "Content-Length: " + body.length + "\r\n"
                    + "Connection: close\r\n\r\n";
            OutputStream out = client.getOutputStream();
            out.write(header.getBytes(StandardCharsets.US_ASCII));
            out.write(body);
            out.flush();
        } catch (Exception ignored) {
            // ignore
        }
    }

    private String escapeHtml(String s) {
        if (s == null) return "";
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;");
    }

    public synchronized void stop() {
        stopped = true;
        if (serverSocket != null) {
            try {
                serverSocket.close();
            } catch (Exception ignored) {
                // ignore
            }
            serverSocket = null;
        }
    }
}
