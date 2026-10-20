import { InjectionToken } from '@angular/core';

export const MANAGEMENT_API_CONTEXT = 'https://w3id.org/edc/connector/management/v2';

export const BASE_PATH = new InjectionToken<string>('basePath');

export const QUERY_LIMIT = 1000;

export const COLLECTION_FORMATS = {
    'csv': ',',
    'tsv': '   ',
    'ssv': ' ',
    'pipes': '|'
}

export const MIME_TO_EXTENSION: Record<string, string> = {
    'application/json': '.json',
    'text/plain': '.txt',
    'text/csv': '.csv',
    'application/pdf': '.pdf',
    'image/png': '.png',
    'image/jpeg': '.jpg',
    'application/octet-stream': '.bin',
    // Add more mappings as needed
};

export const getMediaTypes = (): string[] => {
    // Return an array of all MIME types (keys from the object)
    return Object.keys(MIME_TO_EXTENSION);
};

// How much of a download is read to recognise untyped JSON or text.
const SNIFF_BYTES = 8 * 1024;

/**
 * Extension for a downloaded file. The Content-Type is matched without its parameters
 * ("application/json; charset=utf-8"); untyped or octet-stream content is recognised as
 * JSON or text from its first bytes and is otherwise binary.
 */
export async function fileExtensionFor(contentType: string | null, content: Blob, url?: string): Promise<string> {
    const mediaType = contentType?.split(';')[0].trim().toLowerCase();
    if (mediaType && mediaType !== 'application/octet-stream' && MIME_TO_EXTENSION[mediaType]) {
        return MIME_TO_EXTENSION[mediaType];
    }
    const urlExtension = extensionInUrl(url);
    if (urlExtension) {
        return urlExtension;
    }
    const head = await content.slice(0, SNIFF_BYTES).arrayBuffer();
    return textExtension(head, content.size <= SNIFF_BYTES) ?? '.bin';
}

function extensionInUrl(url?: string): string | null {
    if (!url) {
        return null;
    }
    try {
        const pathname = new URL(url).pathname;
        const lastDot = pathname.lastIndexOf('.');
        return lastDot > pathname.lastIndexOf('/') ? pathname.substring(lastDot) : null;
    } catch {
        return null;
    }
}

function textExtension(head: ArrayBuffer, complete: boolean): string | null {
    let text: string;
    try {
        // stream: a multi-byte character cut off at the end of the head is not an error
        text = new TextDecoder('utf-8', { fatal: true }).decode(head, { stream: true });
    } catch {
        return null;
    }
    const trimmed = text.replace(/^\uFEFF/, '').trimStart();
    if (!trimmed || text.includes('\u0000')) {
        return null;
    }
    // A truncated head cannot be parsed, so only a complete file has to be valid JSON.
    const looksLikeJson = trimmed.startsWith('{') || trimmed.startsWith('[');
    return looksLikeJson && (!complete || isJson(text)) ? '.json' : '.txt';
}

function isJson(text: string): boolean {
    try {
        JSON.parse(text);
        return true;
    } catch {
        return false;
    }
}
