export interface SceneMedia {
  poster: string;
  posterMobile: string;
  desktop: string;
  mobile: string;
  compatible: string;
  foreground?: { desktop: string; mobile: string; width: number; height: number };
}

const scenes = new Map<string, SceneMedia>(['athletics', 'football', 'badminton', 'swimming'].map((slug) => {
  const path = '/media/velocity/' + slug;
  return [slug, {
    poster: path + '-poster.webp',
    posterMobile: path + '-poster-mobile.webp',
    desktop: path + '-desktop.webm',
    mobile: path + '-mobile.webm',
    compatible: path + '-compatible.mp4',
    ...(slug === 'athletics' && { foreground: {
      desktop: path + '-foreground.webp',
      mobile: path + '-foreground-mobile.webp',
      width: 984,
      height: 1086,
    } }),
  }];
}));

export function getSceneMedia(slug: string) {
  return scenes.get(slug);
}
