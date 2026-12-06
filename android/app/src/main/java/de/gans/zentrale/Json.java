package de.gans.zentrale;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Kleines JSON ohne Android-Teile (damit der Update-Bote auch in einem gewöhnlichen Java-Test läuft):
 * lesen → Map / List / String / Double / Boolean / null; schreiben aus denselben Typen (plus Long/Integer).
 */
final class Json {
    private final String s;
    private int i;

    private Json(String s) {
        this.s = s;
    }

    static Object lesen(String text) {
        Json j = new Json(text == null ? "" : text);
        j.leer();
        Object o = j.wert();
        j.leer();
        if (j.i != j.s.length()) {
            throw new IllegalArgumentException("JSON: Rest nach Position " + j.i);
        }
        return o;
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> objekt(String text) {
        Object o = lesen(text);
        if (!(o instanceof Map)) {
            throw new IllegalArgumentException("JSON: kein Objekt");
        }
        return (Map<String, Object>) o;
    }

    private void leer() {
        while (i < s.length() && Character.isWhitespace(s.charAt(i))) {
            i++;
        }
    }

    private Object wert() {
        if (i >= s.length()) {
            throw new IllegalArgumentException("JSON: Ende");
        }
        char c = s.charAt(i);
        if (c == '{') {
            Map<String, Object> m = new LinkedHashMap<>();
            i++;
            leer();
            if (s.charAt(i) == '}') {
                i++;
                return m;
            }
            while (true) {
                leer();
                String k = text();
                leer();
                erwarte(':');
                leer();
                m.put(k, wert());
                leer();
                if (s.charAt(i) == ',') {
                    i++;
                    continue;
                }
                erwarte('}');
                return m;
            }
        }
        if (c == '[') {
            List<Object> l = new ArrayList<>();
            i++;
            leer();
            if (s.charAt(i) == ']') {
                i++;
                return l;
            }
            while (true) {
                leer();
                l.add(wert());
                leer();
                if (s.charAt(i) == ',') {
                    i++;
                    continue;
                }
                erwarte(']');
                return l;
            }
        }
        if (c == '"') {
            return text();
        }
        if (s.startsWith("true", i)) {
            i += 4;
            return Boolean.TRUE;
        }
        if (s.startsWith("false", i)) {
            i += 5;
            return Boolean.FALSE;
        }
        if (s.startsWith("null", i)) {
            i += 4;
            return null;
        }
        int a = i;
        while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) {
            i++;
        }
        if (a == i) {
            throw new IllegalArgumentException("JSON: unerwartet '" + c + "'");
        }
        return Double.parseDouble(s.substring(a, i));
    }

    private void erwarte(char c) {
        if (i >= s.length() || s.charAt(i) != c) {
            throw new IllegalArgumentException("JSON: '" + c + "' erwartet bei " + i);
        }
        i++;
    }

    private String text() {
        erwarte('"');
        StringBuilder b = new StringBuilder();
        while (true) {
            char c = s.charAt(i++);
            if (c == '"') {
                return b.toString();
            }
            if (c == '\\') {
                char e = s.charAt(i++);
                switch (e) {
                    case 'n': b.append('\n'); break;
                    case 't': b.append('\t'); break;
                    case 'r': b.append('\r'); break;
                    case 'b': b.append('\b'); break;
                    case 'f': b.append('\f'); break;
                    case 'u': b.append((char) Integer.parseInt(s.substring(i, i + 4), 16)); i += 4; break;
                    default: b.append(e);
                }
            } else {
                b.append(c);
            }
        }
    }

    static String schreiben(Object o) {
        StringBuilder b = new StringBuilder();
        schreiben(o, b);
        return b.toString();
    }

    private static void schreiben(Object o, StringBuilder b) {
        if (o == null) {
            b.append("null");
        } else if (o instanceof String) {
            b.append('"');
            String t = (String) o;
            for (int k = 0; k < t.length(); k++) {
                char c = t.charAt(k);
                if (c == '"' || c == '\\') {
                    b.append('\\').append(c);
                } else if (c < 0x20) {
                    b.append(String.format("\\u%04x", (int) c));
                } else {
                    b.append(c);
                }
            }
            b.append('"');
        } else if (o instanceof Map) {
            b.append('{');
            boolean erst = true;
            for (Map.Entry<?, ?> e : ((Map<?, ?>) o).entrySet()) {
                if (!erst) {
                    b.append(',');
                }
                erst = false;
                schreiben(String.valueOf(e.getKey()), b);
                b.append(':');
                schreiben(e.getValue(), b);
            }
            b.append('}');
        } else if (o instanceof List) {
            b.append('[');
            boolean erst = true;
            for (Object x : (List<?>) o) {
                if (!erst) {
                    b.append(',');
                }
                erst = false;
                schreiben(x, b);
            }
            b.append(']');
        } else if (o instanceof Double) {
            double d = (Double) o;
            if (d == Math.rint(d) && Math.abs(d) < 1e15) {
                b.append((long) d);
            } else {
                b.append(d);
            }
        } else {
            b.append(o);                                 // Boolean, Long, Integer
        }
    }

    static String str(Object o) {
        return o == null ? "" : (o instanceof Double ? schreiben(o) : String.valueOf(o));
    }

    static long zahl(Object o) {
        if (o instanceof Number) {
            return ((Number) o).longValue();
        }
        try {
            return Long.parseLong(String.valueOf(o));
        } catch (Exception e) {
            return 0;
        }
    }
}
