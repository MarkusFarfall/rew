import type { Options } from "./profiles";
import { gameFields, gameValues } from "./direction";

const byChoice: Record<string, string[]> = {
  "2D":["physics-2d","sprite-motion","atlas"], "2.5D":["planar-3d"], "3D":["physics-movement"],
  Platformer:["platformer","checkpoints"], Puzzle:["puzzles"], Action:["combat-system","abilities"],
  Racing:["vehicle","checkpoints"], Strategy:["strategy","economy"], Roguelike:["roguelike","progression"],
  Survival:["survival","inventory","worldbuilding","optimization"], Adventure:["quests","checkpoints"],
  RPG:["rpg","quests","inventory","progression"],
  "Side view":[], "Top down":["topdown"], Isometric:["isometric"],
  "First person":["first-person"], "Third person":["third-person"],
  "Pixel art":["pixel"], Cartoon:["stylized"], Realistic:["rendering"], "Low poly":["graphics"],
  Gamepad:["gamepad"], Touch:["touch"], "Keyboard and mouse":["rebind"], Keyboard:["rebind"],
  "Collect items":["objectives"], "Reach the finish":["checkpoints"], "Survive a timer":["objectives"],
  "Defeat the boss":["boss","combat-system"], "Solve a puzzle":["puzzles"],
  URP:["urp"], HDRP:["hdrp"], Desktop:["desktop"], Android:["android"], iOS:["ios"], WebGL:["webgame"],
};
const profileDefaults: Record<string,string[]> = {
  pixel:["unity-sprite-motion","unity-parallax"], tiles:["unity-physics-2d"],
  escape:["unity-puzzles"], coop:["unity-gamepad"], loop:["unity-checkpoints"],
  "combat-system":["unity-abilities"], quests:["unity-progression"],
  "blender-video":["blender-camera-framing"], city:["blender-modular-level"],
};
export const updatedProfiles = new Set([...Object.keys(profileDefaults),"game","world","character","inventory","unity-ui","unity-code","animation","pipeline","vehicle"]);

export function recommendations(id:string, o:Options, keys:string[]) {
  const result = new Map<string,string>();
  function add(reason:string, ...skills:string[]) {
    for(const skill of skills) if(!result.has(skill)) result.set(skill,reason);
  }
  add("Профиль", ...(profileDefaults[id] ?? []));
  const blender = o.engine === "blender" || o.engine === "both";
  const unity = o.engine !== "blender";
  if (id === "game") {
    const values: Record<string,string> = {};
    for(const field of gameFields) {
      const raw=o.choices["game:"+field[0]];
      if (!gameValues(field,o).includes(raw)) continue;
      const [ru,en=ru]=raw.split("|");
      values[field[0]]=en;
      if (unity) add(ru,...(byChoice[en] ?? []).map(name=>"unity-"+name));
    }
    if(unity) {
      if(values.camera==="Side view" && values.dimension!=="3D") add("Вид сбоку","unity-parallax");
      if(!values.controls && ["Android","iOS"].includes(values.target)) add("Мобильная платформа","unity-touch");
      if(values.dimension==="2D" && values.genre==="Platformer") add("2D-платформер","unity-tiles");
    }
    if(blender) {
      if(o.engine==="blender") add("Прототип во вьюпорте","blender-game-prototype");
      if(values.dimension==="2D") add("2D","blender-sprite-sheet");
      else {
        add("Геометрия уровня","blender-modular-level");
        if(values.camera==="Third person" || values.genre==="RPG") add("Модель героя","blender-game-character");
      }
      if(values.genre==="Racing") add("Гонки","blender-hardsurface-modeling");
      if(values.art==="Realistic") add("Реализм","blender-pbr-materials");
      if(values.art==="Cartoon") add("Стилизация","blender-stylized-npr");
      if(values.art==="Low poly") add("Low poly","blender-game-optimization");
    }
  }
  if(id==="world" && blender) add("Локация","blender-modular-level");
  if(id==="character" && blender) add("Модель героя","blender-game-character");
  if(id==="pipeline" && o.choices.pipeline==="new") add("Создание ассета","blender-game-optimization");
  if(id==="inventory" && keys.includes("trade")) add("Торговля","unity-economy");
  if(keys.includes("progress")) add("Прогресс","unity-savegame","unity-progression");
  if(keys.includes("pad")) add("Геймпад","unity-gamepad");
  if(keys.includes("mobile")) add("Мобильный интерфейс","unity-touch");
  if(keys.includes("locale")) add("Локализация","unity-locale");
  if(keys.includes("poseLoop") && (blender || o.engine==="auto")) add("Зацикливание","blender-loop-motion");
  if(keys.includes("combat")) add("Бой","unity-abilities");
  if(keys.includes("input") && ["character","unity-code","vehicle"].includes(id)) add("Управление","unity-rebind");
  if(keys.includes("nav")) add("Навигация","unity-navmesh");
  return result;
}
