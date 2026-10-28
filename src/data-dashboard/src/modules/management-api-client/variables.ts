import { InjectionToken } from '@angular/core';
import type mimeInstance from 'mime';

type Mime = typeof mimeInstance;

export const MANAGEMENT_API_CONTEXT = 'https://w3id.org/edc/connector/management/v2';

export const BASE_PATH = new InjectionToken<string>('basePath');

export const QUERY_LIMIT = 1000;

export const COLLECTION_FORMATS = {
    'csv': ',',
    'tsv': '   ',
    'ssv': ' ',
    'pipes': '|'
}

// Suggestions in the asset editor's Content Type list; "Other" takes any type.
const MEDIA_TYPES = [
    'application/json',
    'text/plain',
    'text/csv',
    'application/pdf',
    'image/png',
    'image/jpeg',
    'image/gif',
    'image/tiff',
    'image/svg+xml',
    'application/xml',
    'application/geo+json',
    'application/zip',
    'application/gzip',
    'application/x-netcdf',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/octet-stream',
];

export const getMediaTypes = (): string[] => [...MEDIA_TYPES];

// Where mime's database and the consumer backend's /etc/mime.types differ - an unusual pick such as
// ".jpeg" for JPEG, or a type one of them lacks. src/consumer-backend-py/naming.py holds the same list.
const PREFERRED_EXTENSIONS: Record<string, string> = {
    'image/jpeg': '.jpg',
    'image/tiff': '.tif',
    'application/xml': '.xml',
    'application/x-netcdf': '.nc',
    'application/vnd.apache.parquet': '.parquet',
    'application/x-hdf5': '.h5',
    'application/x-bzip2': '.bz2',
    'audio/mpeg': '.mp3',
};

// Types that say nothing about the payload, so the file is named from other clues.
const GENERIC_MEDIA_TYPES = new Set([
    'application/octet-stream',
    'binary/octet-stream',
    'application/unknown',
    'application/download',
    'application/force-download',
    'application/x-download',
]);

// How much of a download is read to check it against a type and to recognise it.
const SNIFF_BYTES = 8 * 1024;

/**
 * Extension for a downloaded file. Same order as the consumer backend, see "File Type
 * Handling" in src/consumer-backend-py/README.md.
 */
export async function fileExtensionFor(
    content: Blob,
    declaredType: string | null | undefined,
    responseType: string | null,
    url?: string,
): Promise<string> {
    // loaded on the first download, which keeps both libraries out of the initial bundle
    const [{ default: mime }, { fileTypeFromBlob }] = await Promise.all([import('mime'), import('file-type')]);
    const head = new Uint8Array(await content.slice(0, SNIFF_BYTES).arrayBuffer());
    const text = asText(head);
    const complete = content.size <= SNIFF_BYTES;
    for (const type of [declaredType, responseType]) {
        const [mediaType, extension] = describe(type, mime);
        if (extension && fitsContent(mediaType, text, complete)) {
            return extension;
        }
    }
    const urlExtension = extensionInUrl(url);
    if (urlExtension) {
        return urlExtension;
    }
    // file-type throws on a malformed file (e.g. a cut-off TIFF) instead of answering undefined
    const detected = await fileTypeFromBlob(content).catch(() => undefined);
    if (detected) {
        return `.${detected.ext}`;
    }
    return text?.trim() ? (looksLikeJson(text, complete) ? '.json' : '.txt') : '.bin';
}

/**
 * [media type, extension] of a declared or served type. A bare "MMZX" or ".png" typed into the
 * asset editor has an extension, and a media type when mime knows it.
 */
function describe(type: string | null | undefined, mime: Mime): [string | null, string | null] {
    const token = type?.split(';')[0].trim().toLowerCase() ?? '';
    if (!token || GENERIC_MEDIA_TYPES.has(token)) {
        return [null, null];
    }
    if (!token.includes('/')) {
        const name = token.replace(/^\./, '');
        return isExtensionToken(name) ? [mime.getType(name), `.${name}`] : [null, null];
    }
    const known = PREFERRED_EXTENSIONS[token] ?? mime.getExtension(token);
    if (known) {
        return [token, known.startsWith('.') ? known : `.${known}`];
    }
    // unregistered, e.g. application/x-mmzx or application/gpx+xml: name the file after the subtype
    const name = token.split('/')[1].replace(/^x-/, '').split('+')[0];
    return [token, isExtensionToken(name) ? `.${name}` : null];
}

// A JSON type needs content that looks like JSON, any other text type UTF-8 text.
function fitsContent(mediaType: string | null, text: string | null, complete: boolean): boolean {
    const type = mediaType ?? '';
    const subtype = type.split('/').pop()!;
    if (subtype === 'json' || subtype.endsWith('+json')) {
        return text !== null && looksLikeJson(text, complete);
    }
    if (type.startsWith('text/') || subtype === 'xml' || subtype.endsWith('+xml')) {
        return text !== null;
    }
    return true;
}

function extensionInUrl(url?: string): string | null {
    if (!url) {
        return null;
    }
    try {
        const name = new URL(url).pathname.split('/').pop()!;
        const lastDot = name.lastIndexOf('.');
        const extension = name.substring(lastDot + 1).toLowerCase();
        return lastDot > 0 && isExtensionToken(extension) ? `.${extension}` : null;
    } catch {
        return null;
    }
}

function isExtensionToken(value: string): boolean {
    return /^[a-z0-9]{1,10}$/.test(value) && /[a-z]/.test(value);
}

function asText(head: Uint8Array): string | null {
    try {
        // stream: a multi-byte character cut off at the end of the head is not an error
        const text = new TextDecoder('utf-8', { fatal: true }).decode(head, { stream: true });
        return text.includes('\u0000') ? null : text.replace(/^\uFEFF/, '');
    } catch {
        return null;
    }
}

// A truncated head cannot be parsed, so only a complete file has to be valid JSON.
function looksLikeJson(text: string, complete: boolean): boolean {
    const trimmed = text.trimStart();
    if (!trimmed.startsWith('{') && !trimmed.startsWith('[')) {
        return false;
    }
    if (!complete) {
        return true;
    }
    try {
        JSON.parse(text);
        return true;
    } catch {
        return false;
    }
}