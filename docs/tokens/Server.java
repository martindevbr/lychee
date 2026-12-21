import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicInteger;

public class Server {
    static final AtomicInteger hits = new AtomicInteger();

    static String escapeHtml(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;").replace("'", "&#39;");
    }

    static String queryParam(String query, String key) {
        if (query == null) return null;
        for (String pair : query.split("&")) {
            String[] kv = pair.split("=", 2);
            if (kv[0].equals(key) && kv.length == 2) return URLDecoder.decode(kv[1], StandardCharsets.UTF_8);
        }
        return null;
    }

    static void reply(HttpExchange ex, int status, String type, String body) throws IOException {
        byte[] data = body.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", type);
        ex.sendResponseHeaders(status, data.length);
        try (OutputStream out = ex.getResponseBody()) {
            out.write(data);
        }
    }

    public static void main(String[] args) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress(8080), 0);
        server.createContext("/", ex -> {
            int n = hits.incrementAndGet();
            String path = ex.getRequestURI().getPath();
            if (path.equals("/")) {
                String name = queryParam(ex.getRequestURI().getRawQuery(), "name");
                reply(ex, 200, "text/html", "<h1>Hello, " + escapeHtml(name == null ? "world" : name) + "!</h1>");
            } else if (path.equals("/api/hits")) {
                reply(ex, 200, "application/json", "{\"hits\":" + n + "}");
            } else {
                reply(ex, 404, "text/plain", "not found");
            }
        });
        server.start();
    }
}
