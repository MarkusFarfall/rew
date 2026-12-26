import { Scan, Grid2X2, Languages, Mountain, Route, Images, Globe, Users, PenTool, PanelsTopLeft, Cable, UnfoldVertical, Layers3, Gem, Shirt, Slice, Building2, CloudRain, Smile, History, KeyRound, Waves } from "lucide-react";
import {
  Layers, Save, Download, BookOpen, Search, WandSparkles, Unplug,
  SlidersHorizontal, ChevronDown, Copy, PanelLeft, PanelRight, X,
  LayoutDashboard, Boxes, Box, Braces, Gamepad2, Map, PersonStanding, Bot,
  Backpack, Swords, Car, MessagesSquare, Gauge, Orbit, House, Camera,
  PackageOpen, Sun, Clapperboard, Bug, ClipboardCheck, Film, Video, Compass,
  type LucideIcon,
} from "lucide-react";

export const icons = {
  logo: <Layers />, disk: <Save />, all: <Download />, help: <BookOpen />,
  search: <Search />, example: <WandSparkles />, connect: <Unplug />,
  settings: <SlidersHorizontal />, chevron: <ChevronDown />, copy: <Copy />,
  download: <Download />, profiles: <PanelLeft />, builder: <SlidersHorizontal />,
  preview: <PanelRight />, close: <X />,
};

const symbols: Record<string, LucideIcon> = {
  pixel: Scan,
  tiles: Grid2X2,
  locale: Languages,
  terrain: Mountain,
  navmesh: Route,
  atlas: Images,
  webgame: Globe,
  coop: Users,
  ink: PenTool,
  boards: PanelsTopLeft,
  cables: Cable,
  exploded: UnfoldVertical,
  paper: Layers3,
  jewels: Gem,
  clothlab: Shirt,
  slices: Slice,
  city: Building2, weather: CloudRain, face: Smile, loop: History, escape: KeyRound, sound: Waves,
  "unity-ui": LayoutDashboard, universal: Compass, master: Boxes, blender: Box,
  "unity-code": Braces, game: Gamepad2, world: Map, character: PersonStanding,
  ai: Bot, inventory: Backpack, "combat-system": Swords, vehicle: Car,
  quests: MessagesSquare, optimization: Gauge, vfx: Orbit, architecture: House,
  product: Camera, pipeline: PackageOpen, lookdev: Sun, animation: Clapperboard,
  debug: Bug, audit: ClipboardCheck, "blender-video": Film, "unity-video": Video,
};

export function ProfileIcon({ id }: { id: string }) {
  const Icon = symbols[id] ?? Layers;
  return <Icon aria-hidden />;
}
