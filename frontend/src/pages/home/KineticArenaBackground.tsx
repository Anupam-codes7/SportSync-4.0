export function KineticArenaBackground() {
  return <div className="kinetic-arena-background" aria-hidden="true">
    <div className="arena-atmosphere" />
    <div className="arena-floodlights" />
    <svg className="arena-perspective" viewBox="0 0 1440 560" preserveAspectRatio="xMidYMax slice" fill="none">
      <path d="M450 560 820 290Q900 232 1440 245M604 560 880 318Q1020 250 1440 266M758 560 942 346Q1100 277 1440 288M912 560 1010 374Q1190 305 1440 312M1066 560 1080 402Q1260 337 1440 340M1220 560 1156 432Q1320 371 1440 367" />
    </svg>
  </div>;
}
