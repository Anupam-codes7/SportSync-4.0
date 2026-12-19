export default function FlowingMenu(props: {
  items: { link: string; image: string; text: string }[];
  ariaLabel: string; align: 'left'; showArrow: boolean; speed: number; stretch: number;
  magnet: number; followCursor: number; textColor: string; bgColor: string;
  marqueeBgColor: string; marqueeTextColor: string; borderColor: string; intro: boolean;
}): React.JSX.Element;
