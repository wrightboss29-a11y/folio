export type ArticleImageEntry = { name: string; file: Blob };

type StoredArticleImage = { name: string; blob: Blob };
export type StoredArticleCapture = {
  key: string;
  title: string;
  contentVersion: string;
  savedAt: string;
  bytes: number;
  images: StoredArticleImage[];
};

type CaptureUsage = { key: string; bytes: number; savedAt: string };

const DATABASE_NAME = 'folio-article-screenshots';
const DATABASE_VERSION = 1;
const CAPTURES_STORE = 'captures';
const USAGE_STORE = 'usage';
const MAX_ARTICLE_BYTES = 25 * 1024 * 1024;
const MAX_TOTAL_BYTES = 100 * 1024 * 1024;

function openDatabase(): Promise<IDBDatabase> {
  if (typeof indexedDB === 'undefined') {
    return Promise.reject(new Error('This browser does not support local screenshot storage.'));
  }
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE_NAME, DATABASE_VERSION);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(CAPTURES_STORE)) {
        database.createObjectStore(CAPTURES_STORE, { keyPath: 'key' });
      }
      if (!database.objectStoreNames.contains(USAGE_STORE)) {
        database.createObjectStore(USAGE_STORE, { keyPath: 'key' });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error('Could not open local screenshot storage.'));
    request.onblocked = () => reject(new Error('Local screenshot storage is busy in another Folio window.'));
  });
}

export async function loadArticleCapture(key: string): Promise<StoredArticleCapture | null> {
  const database = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = database.transaction(CAPTURES_STORE, 'readonly');
    const request = transaction.objectStore(CAPTURES_STORE).get(key);
    request.onsuccess = () => resolve((request.result as StoredArticleCapture | undefined) || null);
    request.onerror = () => reject(request.error || new Error('Could not read the saved screenshots.'));
    transaction.oncomplete = () => database.close();
    transaction.onabort = () => {
      database.close();
      reject(transaction.error || new Error('Could not read the saved screenshots.'));
    };
  });
}

export async function saveArticleCapture(
  key: string,
  title: string,
  contentVersion: string,
  images: ArticleImageEntry[],
): Promise<StoredArticleCapture> {
  if (!images.length) throw new Error('Add or create an image before saving.');
  const bytes = images.reduce((total, image) => total + image.file.size, 0);
  if (bytes > MAX_ARTICLE_BYTES) {
    throw new Error('This article’s images exceed the 25 MB per-article limit. Remove some images, then try again.');
  }

  const database = await openDatabase();
  const savedAt = new Date().toISOString();
  const record: StoredArticleCapture = {
    key,
    title,
    contentVersion,
    savedAt,
    bytes,
    images: images.map(({ name, file }) => ({ name, blob: file })),
  };

  return new Promise((resolve, reject) => {
    let failure: Error | null = null;
    const transaction = database.transaction([CAPTURES_STORE, USAGE_STORE], 'readwrite');
    const captureStore = transaction.objectStore(CAPTURES_STORE);
    const usageStore = transaction.objectStore(USAGE_STORE);
    const usageRequest = usageStore.getAll();

    usageRequest.onsuccess = () => {
      const otherBytes = (usageRequest.result as CaptureUsage[])
        .filter(item => item.key !== key)
        .reduce((total, item) => total + item.bytes, 0);
      if (otherBytes + bytes > MAX_TOTAL_BYTES) {
        failure = new Error('Folio keeps up to 100 MB of article images on this device. Remove a saved copy from another article to free space.');
        transaction.abort();
        return;
      }
      captureStore.put(record);
      usageStore.put({ key, bytes, savedAt } satisfies CaptureUsage);
    };
    usageRequest.onerror = () => {
      failure = new Error('Could not check local screenshot storage.');
      transaction.abort();
    };
    transaction.oncomplete = () => {
      database.close();
      resolve(record);
    };
    transaction.onerror = () => {
      if (!failure) failure = transaction.error || new Error('Could not save screenshots on this device.');
    };
    transaction.onabort = () => {
      database.close();
      reject(failure || transaction.error || new Error('Could not save screenshots on this device.'));
    };
  });
}

export async function deleteArticleCapture(key: string): Promise<void> {
  const database = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = database.transaction([CAPTURES_STORE, USAGE_STORE], 'readwrite');
    transaction.objectStore(CAPTURES_STORE).delete(key);
    transaction.objectStore(USAGE_STORE).delete(key);
    transaction.oncomplete = () => {
      database.close();
      resolve();
    };
    transaction.onerror = () => {
      database.close();
      reject(transaction.error || new Error('Could not remove the saved screenshots.'));
    };
    transaction.onabort = () => {
      database.close();
      reject(transaction.error || new Error('Could not remove the saved screenshots.'));
    };
  });
}
