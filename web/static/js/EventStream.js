/**
 * Reads the server-sent events of a response and returns the data of the final one.
 *
 * A network chunk may end anywhere, even inside a character, so only whole events are parsed.
 * Throws the error that the server reports, or one if the connection ends without a result.
 */
export async function readEventStream(response, onProgress) {
    if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(body?.error ?? `The server answered with an error (${response.status}).`);
    }
    if (!response.body)
        throw new Error("The server sent an empty response.");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = "";
    while (true) {
        const { value, done } = await reader.read();
        pending += done ? decoder.decode() : decoder.decode(value, { stream: true });
        const events = pending.split("\n\n");
        pending = events.pop() ?? "";
        for (const text of events) {
            if (!text.startsWith("data: "))
                continue;
            const event = JSON.parse(text.slice("data: ".length));
            if (event.type === 'progress')
                onProgress(event.p, event.m, event.d);
            else if (event.type === 'error')
                throw new Error(event.msg);
            else
                return event.data;
        }
        if (done)
            throw new Error("The connection was closed before the fact label was ready.");
    }
}
//# sourceMappingURL=EventStream.js.map