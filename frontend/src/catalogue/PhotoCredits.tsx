const credits = [
  ['cricket', 'Harrias', 'https://commons.wikimedia.org/wiki/File:Mithali_Raj_Truro_2012_square.jpg', 'CC BY-SA 3.0', 'https://creativecommons.org/licenses/by-sa/3.0/', 'Resized and compressed.'],
  ['basketball', 'B Wendell Jones', 'https://commons.wikimedia.org/wiki/File:2013_Virginia_Tech_-_Robert_Morris_-_Vanessa_Panousis_jump_shot.jpg', 'CC BY-SA 2.0', 'https://creativecommons.org/licenses/by-sa/2.0/', 'Resized and compressed.'],
  ['tennis', 'Tennispictures', 'https://commons.wikimedia.org/wiki/File:Forehand.jpg', 'CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/', 'Resized and compressed.'],
  ['boxing', 'Daieuxetdailleurs', 'https://commons.wikimedia.org/wiki/File:Match_Caitlin_PARKER_et_Citlalli_Vanessa_ORTIZ_-_Boxe_f%C3%A9minine_75_kg_tour_pr%C3%A9liminaire_-_Jeux_Olympiques_2024_-_Villepinte_-_2024-07-31_-_05.jpg', 'CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/', 'Cropped, resized and compressed.'],
] as const;

export const hasPhotoCredit = (image: string) => credits.some(([slug]) => image === `/media/${slug}-spotlight.webp`);

export function PhotoCredits({ image }: { image?: string }) {
  const visible = image ? credits.filter(([slug]) => image === `/media/${slug}-spotlight.webp`) : credits;
  if (!visible.length) return null;
  return <details className="sport-photo-credits" id={image ? undefined : 'photo-credits'}>
    <summary>{image ? 'Photo credit' : 'Photo credits'}</summary>
    <ul>{visible.map(([slug, author, source, licence, terms, changes]) => <li key={slug}>
      <a href={source}>{author} · {slug}</a> · <a href={terms}>{licence}</a>. {changes}
    </li>)}</ul>
  </details>;
}
