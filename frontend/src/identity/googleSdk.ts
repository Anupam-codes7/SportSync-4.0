interface GoogleButton {
  initialize(options: {
    client_id: string;
    nonce: string;
    ux_mode: 'popup';
    callback: (response: { credential: string }) => void;
  }): void;
  renderButton(parent: HTMLElement, options: {
    theme: 'outline'; size: 'large'; text?: 'continue_with'; width?: number;
  }): void;
}

type GoogleWindow = Window & { google?: { accounts: { id: GoogleButton } } };
let loadScript: Promise<GoogleButton> | undefined;

export function googleButton(): Promise<GoogleButton> {
  const existing = (window as GoogleWindow).google?.accounts.id;
  if (existing) return Promise.resolve(existing);
  loadScript ??= new Promise<GoogleButton>((resolve, reject) => {
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.async = true;
    const fail = () => {
      clearTimeout(timeout);
      script.remove();
      reject(new Error('Google Sign-In could not load.'));
    };
    const timeout = window.setTimeout(fail, 10000);
    script.onerror = fail;
    script.onload = () => {
      clearTimeout(timeout);
      const loaded = (window as GoogleWindow).google?.accounts.id;
      if (loaded) resolve(loaded);
      else fail();
    };
    document.head.append(script);
  }).catch((error: unknown) => {
    loadScript = undefined;
    throw error;
  });
  return loadScript;
}
