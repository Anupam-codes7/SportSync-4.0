# SportSync media register

## Phase 11.4 · Manifesto montage and demo coach imagery

`frontend/public/media/landing/manifesto.webm` (2,748,269 bytes, VP9) and `manifesto.mp4` (2,333,968 bytes, H.264) are local, silent 960 × 540 derivatives at 24 fps. The track footage spans the loop boundary. The portrait cricket shot keeps the original action in view against a blurred extension. The 960 × 540 and 480 × 270 WebP posters are frames from the athletics footage and weigh 25,648 and 12,068 bytes.

The cut combines four previously registered clips with four newly sourced clips. All eight use the [Pexels License](https://www.pexels.com/license/). The section labels the footage as illustrative.

| Sport | Clip and creator |
| --- | --- |
| Athletics | [Women Running from Bullet Start Position · Yaroslav Shuraev](https://www.pexels.com/video/women-running-from-bullet-start-position-8691727/), existing |
| Football | [Football Players Running during a Match · Luis Quintero](https://www.pexels.com/video/football-players-running-during-a-match-15449021/), existing |
| Swimming | [A Woman Swimming in the Pool · Tima Miroshnichenko](https://www.pexels.com/video/a-woman-swimming-in-the-pool-6011935/), existing |
| Badminton | [Energetic Indoor Badminton Match in Gymnasium · Calvin Seng](https://www.pexels.com/video/energetic-indoor-badminton-match-in-gymnasium-32029245/), existing |
| Cricket | [Exciting Cricket Match on Sunny Day · Shulabh Singh Chauhan](https://www.pexels.com/video/exciting-cricket-match-on-sunny-day-36088022/) |
| Boxing | [A Woman Hitting the Punching Bag · KoolShooters](https://www.pexels.com/video/a-woman-hitting-the-punching-bag-9945086/) |
| Basketball | [Person Shooting a Ball · olia danilevich](https://www.pexels.com/video/person-shooting-a-ball-4965424/) |
| Tennis | [A Person Playing Tennis · cottonbro studio](https://www.pexels.com/video/a-person-playing-tennis-10340700/) |

The coach directory, profiles and homepage preview reuse the registered Phase 08 Judo training illustration and other existing sport-specific artwork. Profiles disclose illustrative training imagery and demo status. The [coverage report](PRODUCTION_AUDIT.md#phase-114--professor-requested-homepage-refinements) lists the source groups and local validation.

## Phase 08.1 · Logo 14

The user-supplied Logo 14 reference was redrawn as transparent SVG paths. The shared geometry includes the runner, open arc, motion trails and outlined italic wordmark. The stacked lockup retains “Your Sporting Hub.” The reference image, numbered badge and background were excluded from the published artwork.

- `frontend/public/media/brand/` contains the dark- and light-background horizontal and stacked lockups, both icon tones and a monochrome horizontal SVG. Files range from 1,745 to 3,458 bytes.
- `frontend/public/favicon.svg` and `favicon.ico` are 1,871 and 4,122 bytes. The touch icon and 192×192 and 512×512 application PNGs are 8,954, 9,567 and 26,161 bytes.
- The React `Brand` component and the asset-rendering script share the same vector paths. The site inlines the paths for brand placements and links the versioned browser icons separately.

## Phase 08 · Sports and equipment illustrations

The built-in ImageGen tool created original illustrations of fictional athletes, equipment and settings. SportSync uses them in discovery, Spotlight, cards, sport details and events. Event imagery depicts the sport associated with the fixture. Existing credited photographs and verified facility and coach imagery retain their provenance.

The files live in `frontend/public/media/sports-phase08/`. Each basename has a 1280-pixel `.webp` and a 480-pixel `-small.webp`. The compositions show adult Indian athletes across genders, with varied builds and experience, in contemporary sporting settings.

| Basenames | Image direction |
| --- | --- |
| `volleyball`, `table-tennis`, `squash`, `pickleball`, `water-polo` | Court and pool action with visible equipment and playing surfaces |
| `karate`, `taekwondo`, `judo`, `wrestling` | Controlled sporting technique and practice on mats |
| `gym-fitness`, `yoga`, `gymnastics` | Strength, group studio practice and competitive beam balance |
| `archery`, `chess` | Recurve range and tournament play |
| `equipment` | Multi-sport gear still life with blue lighting, used on the homepage |

The arena retains the registered layered sprint image and mobile derivative. Scroll drives its position, scale, track lines and floodlights. The source art contains a single running pose per athlete.

## Kinetic experience refinement · Facility illustrations

Built-in ImageGen produced fictional Indian sporting environments for the homepage. The gallery uses labeled illustrations when a publication is missing an actual photo. The original badminton hall stays in use. No facility records were edited.

| Files in `frontend/public/media/landing` | Subject |
| --- | --- |
| `arena-cricket.webp`, `arena-cricket-small.webp` | Covered cricket practice lanes with wickets and green turf |
| `arena-pitch.webp`, `arena-pitch-small.webp` | Football training pitch in morning light |
| `arena-pool.webp`, `arena-pool-small.webp` | Indoor lap pool with lane ropes and starting blocks |
| `arena-track.webp`, `arena-track-small.webp` | Outdoor running track and a contemporary club grandstand |

## Kinetic Athletic Experience · Sports gallery

Built-in ImageGen produced two original illustrative photographs. The site serves the 1280-pixel and 640-pixel WebP variants from `frontend/public/media/landing`. The gallery and catalogue use them where the API still uses generic artwork. The assets represent fictional athletes and venues.

| Asset | Image direction |
| --- | --- |
| `hockey-action.webp` and `hockey-action-small.webp` | Two adult Indian women compete for the ball on blue outdoor field hockey turf in unbranded kits. Low stick handling, natural skin texture and warm stadium rim light. |
| `kabaddi-action.webp` and `kabaddi-action-small.webp` | A barefoot adult Indian raider lunges toward two defenders on a modern indoor kabaddi mat. The action takes place before contact, under cobalt venue lighting with a restrained Volt floor line. |

## Phase 03 · Public landing page

Built-in ImageGen produced five original illustrative images at ₹0 additional expenditure. Local encoding preserves alpha for the three cutouts. Smaller WebP derivatives serve narrow viewports. The badminton hall appears as a contextual illustration only when the selected badminton facility has no published image. The community section reuses the registered adaptive athletics artwork. The events panel uses the previously credited basketball photograph.

| Published files under `frontend/public/media/` | Subject and placement |
| --- | --- |
| `velocity/football-foreground.webp`, `velocity/football-foreground-small.webp` | Indian woman controlling a football. Sports gallery. |
| `velocity/badminton-foreground.webp`, `velocity/badminton-foreground-small.webp` | Indian man returning a shuttle near the net. Sports gallery. |
| `velocity/swimming-foreground.webp`, `velocity/swimming-foreground-small.webp` | Indian woman taking a breath during freestyle. Sports gallery. |
| `landing/coaching-community.webp`, `landing/coaching-community-small.webp` | Indian coach and mixed-age recreational players. Training story. |
| `landing/arena-interior.webp`, `landing/arena-interior-small.webp` | Illustrative modern Indian badminton hall. Facility showcase. |

<details>
<summary>ImageGen prompt set</summary>

Shared cutout prompt: Original SportSync India-focused photoreal sports campaign asset, not a real registered athlete. Transparent background alpha, absolutely no floor, scenery, shadows, text, logos or watermarks. Full body and authentic equipment fully inside image, anatomically accurate, natural skin texture, blue rim lighting from upper right and neutral front fill, plain contemporary premium sportswear. Tall near-square composition with subject centered, clean cutout edges, authentic athletic form.

- Football: Indian adult woman footballer with dark brown skin and an athletic build, cobalt jersey, dark navy shorts, captured in grounded three-quarter action controlling a plain white ball with her near foot, eyes on the field, one foot planted, knee naturally flexed, arms balanced. Ball fully visible, include the complete cleats and hands.
- Badminton: Indian adult man with medium-brown skin, varied natural features, ice-blue top and navy court shorts, lunging forward to play a low forehand net return, regulation badminton racquet and white feather shuttle fully visible, three-quarter front view. Bent forward knee above planted front foot, trailing leg reaching back. Keep whole racket inside frame.
- Swimming: Indian adult woman swimmer in cobalt competition one-piece, goggles and dark cap, mid-freestyle recovery stroke pictured sideways above a narrow ribbon of splashing cyan-blue water. Horizontal action silhouette, visible recovering arm naturally bent, elbow high, face turning for a breath, realistic shoulder mechanics. Keep the full visible body and splash in frame. Only athlete and a narrow local splash on genuine alpha, no water rectangle.
- Training: Original photoreal premium Indian sports campaign editorial artwork for a SportSync homepage coaching story. Landscape 3:2. A mixed-gender small group of adult Indian recreational athletes with varied skin tones and athletic builds at a contemporary Indian multi-sport arena at late afternoon. An Indian woman coach demonstrating a casual badminton forehand grip beside a net while a young adult Indian man in a navy tee and an older Indian woman in a teal warmup top listen, with one other athlete waiting with a racket. Authentic regulation rackets, natural facial features and skin texture, attentive and relaxed interaction, cinematic cool blue shadows and soft warm sidelight. Group framed middle-right with the left edge clear of faces, slightly wide editorial view, no embedded text, no logos, no national symbols, no watermark. Illustrative, do not imply a specific venue.
- Venue: Original photoreal landscape campaign photograph of an illustrative modern Indian multisport arena interior, not a real registered venue. Architectural editorial wide angle from a low sideline at quiet opening hours. Professional badminton court foreground with authentic crisp markings, a regulation low badminton net, warm wood ceiling baffles and a contemporary high-roof indoor hall with cobalt steel and modern concrete. A glimpse of another adjacent court in the depth. No people needed, do not imply facilities beyond visible space. Cool Velocity Blue window light from right and restrained warm overhead lights, clean premium materials, natural textures, realistic geometry and floor lines. 3:2 landscape, no text, no logos, no signage or watermarks, no national flags.

</details>

## Phase 02 · Athletics campaign foreground

The default Arena illustration shows an Indian woman and man sprinting. It was generated for SportSync using the built-in ImageGen tool and is labelled on the site. The foreground is visually independent of the CSS atmosphere, outlined lettering and SVG track lines. The original archived Athletics film plays on request.

| Published file | Resolution and size |
| --- | --- |
| [athletics-foreground.webp](frontend/public/media/velocity/athletics-foreground.webp) | Transparent WebP, 984 × 1086, 186,190 bytes |
| [athletics-foreground-mobile.webp](frontend/public/media/velocity/athletics-foreground-mobile.webp) | Transparent WebP, 540 × 596, 69,190 bytes |

Both are alpha-preserving derivatives of the same original PNG. Future artwork can replace these files at their current dimensions and filenames. Position athletes center-right with full limbs and equipment, cool light from upper right, soft frontal fill and clean transparent edges. The files are selected in [arenaMedia.ts](frontend/src/pages/home/arenaMedia.ts) for [AthleteComposition](frontend/src/pages/home/AthleteComposition.tsx).

<details>
<summary>Original generation prompt</summary>

Use case: ads-marketing. Generate an ORIGINAL photoreal premium India-focused SportsTech website hero cutout on a genuinely TRANSPARENT background. No environment, no floor plate, no cast shadow, no frame, no writing, no logos. Two adult Indian track athletes in full-body mid-stride sprinting, with the complete shoes, hands and head inside the image. Woman with deep brown skin and black hair in a secure running ponytail, cropped premium ice-blue running singlet with navy fitted sprint shorts, foreground lower right, powerful authentic sprint stride, head turned naturally toward the running direction. Man with warm medium brown skin and short black hair, cobalt sleeveless sprint singlet and charcoal sprint shorts, half-step behind and upper left, visible strong opposite stride. Both running toward lower left of camera in three-quarter front view, dynamic diagonal without implausible poses, balanced visibility with clear arm and leg silhouettes, realistic anatomy and natural detailed skin textures. Healthy distinct athletic builds, grounded professional running form, contemporary non-branded sportswear. Soft neutral frontal fill from upper left, dramatic ice-blue edge light from above right, darker cobalt accents, faces readable with natural skin colour. Tight but safe full-body framing with 5% breathing room, some negative space left of the woman for the site's UI, duo grouped center/right. Wide 3:2 or 4:3 composition. Crisp photographic alpha edges including shoelaces and hair. Avoid white/patterned mock-transparency backgrounds, national symbols, bodybuilding poses, and famous faces.

</details>

## Premium public experience

The [sport studies](frontend/public/media/sport-studies) are 24 original SportSync SVGs drawn from sport equipment, court and play geometry. Sixteen replace the shared track fallback on existing published sports. The other eight can appear in synthetic coach or equipment presentations. The diagrams depict a discipline. Equipment stages identify them as sport illustrations, and coach cards label them as demo profile art.

The homepage club guide reuses registered football, badminton, athletics and cricket artwork. Sport imagery contains licensed illustrative photographs and original designs. The four Velocity in Motion films retain their existing sources and credits. No new portrait photography or external media were added. Existing athletics artwork still includes adaptive participation.

## Phase 4G · Event illustrations

Event cards use original CSS court and track geometry authored in [events.css](frontend/src/events/events.css). The artwork is decorative. The catalogue marks synthetic events and introduces no new participant or venue photographs.

## Phase 4F · Achievement badges

Album Rail uses original shield, track and sporting symbols authored as SVG in [Progress.tsx](frontend/src/progress/Progress.tsx). The symbols represent editorial categories. Award evidence comes from private finalized attendance records. No new person or venue photography was introduced.

## Phase 4E · Equipment illustrations

The synthetic training racquet and marker cone use original procedural geometry authored for SportSync in [SpinViewer.tsx](frontend/src/equipment/SpinViewer.tsx). Both are labelled as illustrations. Phase 4E adds no athlete or venue photography to the existing public, coaching, facility, membership and onboarding collection. Catalogue photography accepts approved bundled media with alt text. Additional expenditure was ₹0.

## Phase 4A · Coaching

The four synthetic coach profiles reuse distinct, previously approved Pexels editorial images. Anika uses RF._.studio's `football-discovery`, Farid uses Luthfi Ali Qodri's `badminton-discovery`, Mira uses Kampus Production's `swimming-catalogue`, and Elias uses Sarah Chai's `athletics-detail`. See the original credits and derivatives below. The collection shows women and men in individual and team training settings. The existing site collection also retains adaptive track artwork. Coaching images carry an illustrative demo label, and synthetic qualifications are labelled in the profile. No new media was purchased. [Pexels License](https://www.pexels.com/license/)

## Phase 3C–D · Membership Benefits Journey

The journey reuses the credited Athletics track, Football discovery, Badminton discovery and Swimming detail photography below. These images depict individual and team sporting activity and are labelled illustrative on the membership page. The Card Spread uses CSS and original SportSync track geometry. Additional media expenditure was ₹0.

## Phase 2R · Sports Spotlight and catalogue

Eight featured sports have editorial photography. The new WebP pairs are 480 and 930 px wide. The derivative licences below apply to the image files. The public catalogue and detail pages include the relevant source and licence links.

| Image files | Source and attribution | Licence | Changes |
| --- | --- | --- | --- |
| `cricket-spotlight*.webp` | [Mithali Raj at Truro · Harrias](https://commons.wikimedia.org/wiki/File:Mithali_Raj_Truro_2012_square.jpg) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Resized and compressed. |
| `basketball-spotlight*.webp` | [Vanessa Panousis jump shot · B Wendell Jones](https://commons.wikimedia.org/wiki/File:2013_Virginia_Tech_-_Robert_Morris_-_Vanessa_Panousis_jump_shot.jpg) | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) | Resized and compressed. |
| `tennis-spotlight*.webp` | [Forehand · Tennispictures](https://commons.wikimedia.org/wiki/File:Forehand.jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Resized and compressed. |
| `boxing-spotlight*.webp` | [Parker and Ortiz bout · Daieuxetdailleurs](https://commons.wikimedia.org/wiki/File:Match_Caitlin_PARKER_et_Citlalli_Vanessa_ORTIZ_-_Boxe_f%C3%A9minine_75_kg_tour_pr%C3%A9liminaire_-_Jeux_Olympiques_2024_-_Villepinte_-_2024-07-31_-_05.jpg) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Cropped to the ring, resized and compressed. |

Spotlight reuses the credited Football, Badminton, Swimming and Athletics photo variants below. The collection depicts women and men in team and individual settings. Homepage artwork and films also retain the existing adaptive track illustration. Sixteen catalogue sports use labelled original SportSync track artwork while sport-specific photos are pending. New demo facilities with no matching facility imagery show the photography placeholder. All credited sports images illustrate the discipline.

## Phase 2.2C–D facility imagery

Facility discovery reuses four previously licensed Pexels editorial WebP pairs. Athletics uses Sarah Chai's `athletics-detail`, Football uses RF._.studio's `football-catalogue`, Badminton uses XinCheng Zhang's `badminton-catalogue` and Swimming uses Kampus Production's `swimming-catalogue`. The sources and existing derivatives are credited below. These images are labelled as illustrative wherever used as a facility fallback. A configured facility photo takes priority. Other facility types without a source show a branded unavailable state. [Pexels License](https://www.pexels.com/license/)

## Phase 1R.4V · Final representation correction

Each Arena background is a two-shot edit around the sport itself. Athletics connects women preparing at the starting line with a side-on runner crossing the track. Football cuts between a men's match and women's team practice. Badminton follows a men's indoor doubles rally with women returning a shot. Swimming alternates an overhead view of a woman's freestyle with an underwater view of a male swimmer. The first-shot posters alternate who leads the four scenes.

The four retained source clips are credited in the baseline record below. The new clips and photographs showed Free on their individual Pexels pages when reviewed and downloaded on 11 December 2026. The Pexels licence permits these edits in the SportSync interface and restricts standalone redistribution, misrepresentation, implied endorsement and trademark use. The people and venues shown provide sporting context. [Pexels License](https://www.pexels.com/license/) · [Pexels Terms of Service](https://www.pexels.com/terms-of-service/)

### Additional film sources

| Sport | Shot and contributor | Original provider filename | Download used |
| --- | --- | --- | --- |
| Athletics | [Side View of a Man Running at a Track · KoolShooters](https://www.pexels.com/video/side-view-of-a-man-running-at-a-track-8533913/) | `8533913-uhd_3840_2160_25fps.mp4` | `8533913-hd_1280_720_25fps.mp4` |
| Football | [Football Players Running during a Match · Luis Quintero](https://www.pexels.com/video/football-players-running-during-a-match-15449021/) | `15449021-hd_1920_1080_60fps.mp4` | Same provider filename |
| Badminton | [Energetic Indoor Badminton Match in Gymnasium · Calvin Seng](https://www.pexels.com/video/energetic-indoor-badminton-match-in-gymnasium-32029245/) | `13652315_3840_2160_30fps.mp4` | Same provider filename |
| Swimming | [A Woman Swimming In The Pool · Tima Miroshnichenko](https://www.pexels.com/video/a-woman-swimming-in-the-pool-6011935/) | `6011935-uhd_3840_2160_25fps.mp4` | Same provider filename |

The active derivatives retain the existing filenames in `frontend/public/media/velocity`. The edits use the existing 1280 × 720 desktop and 512 × 640 portrait WebM formats, an 854 × 480 compatibility MP4, and paired WebP posters. The clips are 24 fps with no audio streams. One eight-frame dissolve joins each pair of sport-specific shots. Grades are matched by scene. The portrait Athletics shot tracks the runner laterally to keep the action inside the 4:5 crop. The repeatable cuts and encode parameters are in the local evidence script `.runtime/previews/phase-1r4v-balance/edit-media.py`, using the existing portable FFmpeg.

| Prefix | Duration | `-desktop.webm` | `-mobile.webm` | `-compatible.mp4` | `-poster.webp` | `-poster-mobile.webp` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `athletics` | 6.42 s | 589,477 B | 277,235 B | 562,343 B | 34,150 B | 13,352 B |
| `football` | 7.00 s | 750,521 B | 337,966 B | 693,390 B | 50,992 B | 21,814 B |
| `badminton` | 7.04 s | 1,116,175 B | 496,355 B | 823,026 B | 88,682 B | 33,660 B |
| `swimming` | 7.00 s | 1,453,287 B | 673,646 B | 1,020,490 B | 53,268 B | 20,146 B |

### Additional editorial photographs

| Placement | Pexels source and contributor | Provider file | Optimized base filename |
| --- | --- | --- | --- |
| Athletics detail | [Young fit women jogging on stadium · Sarah Chai](https://www.pexels.com/photo/young-fit-women-jogging-on-stadium-7266771/) | `pexels-photo-7266771.jpeg` | `athletics-detail` |
| Football discovery | [Woman Playing Soccer · RF._.studio](https://www.pexels.com/photo/woman-playing-soccer-3623170/) | `pexels-photo-3623170.jpeg` | `football-discovery` |
| Football catalogue | [Soccer Players on Soccer Field · RF._.studio](https://www.pexels.com/photo/soccer-players-on-soccer-field-3886244/) | `pexels-photo-3886244.jpeg` | `football-catalogue` |
| Badminton discovery | [A Man Playing Badminton · Luthfi Ali Qodri](https://www.pexels.com/photo/a-man-playing-badminton-8713604/) | `pexels-photo-8713604.jpeg` | `badminton-discovery` |
| Badminton catalogue | [Young Man Playing Badminton Indoors · XinCheng Zhang](https://www.pexels.com/photo/young-man-playing-badminton-indoors-31791134/) | `pexels-photo-31791134.jpeg` | `badminton-catalogue` |
| Swimming catalogue | [Woman Swimming in a Lap Pool · Kampus Production](https://www.pexels.com/photo/woman-swimming-in-a-lap-pool-6539731/) | `pexels-photo-6539731.jpeg` | `swimming-catalogue` |
| Swimming detail | [Person in Swimming Goggles in Swimming Pool · Andrea Piacquadio](https://www.pexels.com/photo/person-in-swimming-goggles-in-swimming-pool-3775161/) | `pexels-photo-3775161.jpeg` | `swimming-detail` |

Each `frontend/public/media/editorial` base filename has a width-640 `-small.webp` and a width-1440 `.webp`, except the width-1024 full Football discovery crop. Framing and localized retouching keep equipment and clothing brands away from the focus of the images. Homepage Athletics keeps the existing generated track artwork with a visible illustration label. The four previous SportSync stills each appear once across the current discovery, catalogue and detail placements. Original database image paths and alt text remain available to the presentation fallback, with new alt text paired to each applied editorial photo.

The original `athletics.webp`, `football.webp`, `badminton.webp`, `swimming.webp` and their `-small.webp` variants are generated illustrations. In 1R.5.6 the Athletics catalogue card, Football detail, Badminton detail and Swimming discovery retain those four placements and announce the image as an illustration. Football and Badminton also show a visible illustration label and use the original responsive variants. The seven credited editorial photographs and the existing Athletics discovery illustration retain their distinct placements.

## Phase 1R.4V · Original Velocity in Motion baseline

The four films serve as decorative background art for the matching published homepage sports. Each Pexels asset page listed the clip as Free when verified and downloaded on 11 December 2026. The Pexels License permits adaptation and use in a commercial website. Integrate the footage with the SportSync interface and artwork. The Pexels terms restrict standalone distribution or sale, implied endorsement, inappropriate portrayal and use as a trademark. The encoded excerpts were reviewed for prominent event marks and brands. Contributors are credited here. [Pexels License](https://www.pexels.com/license/) · [Pexels Terms of Service](https://www.pexels.com/terms-of-service/)

| Sport | Footage and author | Original provider filename | Downloaded source filename | Edit from source |
| --- | --- | --- | --- | --- |
| Athletics | [Women Running from Bullet Start Position · Yaroslav Shuraev](https://www.pexels.com/video/women-running-from-bullet-start-position-8691727/) | `8691727-uhd_4096_2160_24fps.mp4` | `8691727-hd_2048_1080_24fps.mp4` | 5.7 s start, 6.7 s cut, poster at 9.0 s |
| Football | [Women Playing Football · Anastasia Shuraeva](https://www.pexels.com/video/women-playing-football-9502522/) | `9502522-uhd_4096_2160_24fps.mp4` | `9502522-hd_2048_1080_24fps.mp4` | 5.1 s start, 6.9 s cut, poster at 9.4 s |
| Badminton | [Teammates Playing Badminton Together · SHVETS production](https://www.pexels.com/video/teammates-playing-badminton-together-8053487/) | `8053487-uhd_3840_2160_25fps.mp4` | `8053487-hd_1280_720_25fps.mp4` | 2.0 s start, 7.6 s cut, poster at 6.2 s |
| Swimming | [A Male Swimmer Training in a Swimming Pool · Kindel Media](https://www.pexels.com/video/a-male-swimmer-training-in-a-swimming-pool-8685953/) | `8685953-hd_1920_1080_30fps.mp4` | `8685953-hd_1280_720_30fps.mp4` | 1.5 s start, 6.6 s cut, poster at 4.6 s |

The downloadable source for each release is identified in the local evidence file `media-downloads.json`. The project serves only edited derivatives from `frontend/public/media/velocity`.

| Filename prefix | `-desktop.webm` | `-mobile.webm` | `-compatible.mp4` | `-poster.webp` | `-poster-mobile.webp` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `athletics` | 782,609 B | 332,014 B | 626,554 B | 38,002 B | 14,040 B |
| `football` | 971,372 B | 392,346 B | 833,318 B | 27,008 B | 11,066 B |
| `badminton` | 1,312,106 B | 563,735 B | 825,271 B | 60,274 B | 20,878 B |
| `swimming` | 1,723,949 B | 732,220 B | 1,177,996 B | 115,928 B | 45,122 B |

Desktop films use VP9 WebM at 1280 × 720. The sport-specific mobile crops are 512 × 640 VP9 WebM. The 854 × 480 H.264 MP4 serves browsers that report no VP9 support. Videos are 24 fps, muted and contain video streams only. The two poster variants use the corresponding crop. A single scene is requested as playback permits.

### Discovery and underlying catalogue imagery

- `athletics-discovery.webp` (150,694 B, 1200 px wide) and `athletics-discovery-mobile.webp` (49,984 B, 650 px wide) show mixed-age track training in an illustrative Indian stadium setting. A woman using a racing wheelchair trains alongside a woman runner and an older man. This was created for SportSync using the built-in imagegen tool on 11 December 2026. The source is the local generated `athletics-discovery.png` and its prompt is recorded in the evidence folder. The scene is illustrative.
- The existing original SportSync Athletics, Football, Badminton and Swimming stills in `frontend/public/media` are the previous phase’s self-hosted creative work. Their original and `-small.webp` versions continue to serve the catalogue and detail pages. The three secondary homepage discovery cards reuse the published stills and API alt text. The Athletics discovery composition adds distinct adult ages, mixed participation and adaptive sporting imagery. The cinematic selection and licence credits reflect source roles as supplied by the contributors.
- The homepage art illustrates sports and training styles. Facility accessibility and adaptive programme availability will be documented when the corresponding verified services exist.

### Encoding

FFmpeg 7.1 was extracted into the ignored local evidence directory from the Windows x64 wheel for `imageio-ffmpeg 0.6.0` after verifying the package-index SHA-256. The executable reports GPL-3.0-or-later and was used as a local build tool. The packaged app has no FFmpeg runtime dependency. [Pinned portable bundle](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files) · [FFmpeg licence](https://ffmpeg.org/legal.html)

Run `.runtime/previews/phase-1r4v/encode-media.ps1` from the repository root with the locally downloaded inputs named for their sports. It runs the following operations per scene, with start, duration, focal crop and poster time set for that source.

```powershell
ffmpeg -ss $start -i $input -t $duration -vf $cropAndScale -an -sn -map_metadata -1 -c:v libvpx-vp9 -pix_fmt yuv420p -deadline good -cpu-used 4 -row-mt 1 -threads 4 -b:v 0 -crf 31 -g 48 $desktopWebm
ffmpeg -ss $start -i $input -t $duration -vf $fallbackCropAndScale -an -sn -map_metadata -1 -c:v libx264 -pix_fmt yuv420p -preset medium -crf 23 -g 48 -movflags +faststart $compatibleMp4
ffmpeg -ss $posterTime -i $input -vf $posterCropAndScale -frames:v 1 -map_metadata -1 -c:v libwebp -quality 82 $desktopPoster
```

The mobile WebM uses CRF 32, and the mobile WebP uses quality 78. The water texture in Swimming uses constrained VP9 settings of 1,900 kb/s average on desktop and 760 kb/s on mobile. Its compatibility MP4 uses CRF 25 and a 1,320 kb/s cap. Each video filter applies a mild grade and 24 fps output. The two generated photo derivatives use FFmpeg’s WebP encoder with quality 82 and 78.
