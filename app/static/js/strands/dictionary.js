// A compact list of common English words (4+ letters) used only to reward
// curiosity: tracing a real word that isn't a theme word earns progress toward
// a hint (like NYT Strands' non-theme words). It doesn't need to be exhaustive
// — it just needs to recognise the everyday words players stumble onto.

const WORDS = `able acid aged also area army away baby back ball band bank base
bath bean bear beat been beer bell belt best bird blue boat body bone book boot
born both bowl bread bring buck bulk burn bush busy cake call calm came camp
card care cart case cash cast cell cent chat chip city clay clip club coal coat
code cold come cook cool cope copy cord core corn cost crew crop dark data date
dawn days dead deal dean dear debt deck deep deer desk dial diet dine dirt dish
dive dock does dome done door dose down draw drop drug drum dual duck dust duty
each earn east easy edge exit face fact fade fail fair fall fame farm fast fate
fear feed feel feet fell felt file fill film find fine fire firm fish five flag
flat flee flew flow food foot ford form fort four free frog from fuel full fund
gain game gate gave gear gene gift girl give glad glow goal goat goes gold golf
gone good gown grab gray grew grid grim grip grow gulf hair half hall hand hang
hard harm hate have hawk head heal heap hear heat heir held hell help herd here
hero hide high hill hint hire hold hole holy home hood hook hope horn host hour
huge hull hunt hurt icon idea inch iron item jail jazz join joke jump jury just
keen keep kept kick kind king kiss kite knee knew knot know lace lack lady laid
lake lamb lamp land lane last late lawn lead leaf lean leap left lend lens less
life lift like lily lime line link lion list live load loaf loan lock loft logo
lone long look loop lord lose loss lost loud love luck lump lung made mail main
make male mall many maple mark mask mass mast mate math meal mean meat meet melt
mend menu mere mesh mild mile milk mill mind mine mint miss mist mode mole monk
mood moon moor more moss most moth move much mule myth nail name navy near neat
neck need nest news next nice nine node none noon norm nose note noun oath oats
odds ogre oily omit once only onto open oral oust oven over pace pack page paid
pain pair pale palm park part past path pave pawn peak pear peel pen pest pick
pier pike pile pill pine pink pint pipe plan play plea plot plow plug plum plus
poem poet pole poll pond pool poor pope pork port pose post pour pray prey prim
prom prop pull pump pure push quit race rack rage raid rail rain rake rank rare
rate read real reap rear reed reef reel rely rent rest rice rich ride ring riot
ripe rise risk road roam roar robe rock rode role roll roof room root rope rose
ruby rude ruin rule rung rush rust sage sail sake sale salt same sand sane save
scan seal seam seat seed seek seem seen self sell send sent shed ship shoe shop
shot show shut sick side sift sign silk sill silo sing sink site size skin skip
slab slam sled slid slim slip slot slow snap snow soak soap soar sock soft soil
sold sole solo some song soon sort soul soup sour span spar spin spot spur stab
stag star stay stem step stir stop stow stub stun such suit sunk sure surf swam
swan swap swat sway swim tail take tale talk tall tame tank tape task team tear
tell tend tent term test text than that thaw them then thin this thus tide tidy
tile till tilt time tiny toad toil told toll tomb tone tool torn tour town trap
tray tree trek trim trip trot true tube tune turn twin type unit unto upon urge
used user vain vale vane vary vase vast veil vein verb very vest vibe view vine
visa void vote wade wage wail wait wake walk wall wand want ward ware warm warn
wart wary wash wave wear weed week weep well went were west what when whip whom
wide wife wild will wind wine wing wink wipe wire wise wish with wits wolf wood
wool word wore work worm worn wrap yard yarn yawn year yell yoga yolk zero zone
about above acorn actor adept adobe adopt adult after agent album alert alien
alike alive allow alone along aloud alpha altar amber amend angel anger angle
apple apron arena arrow ashen aside asset audio avoid awake award awoke bacon
badge basil basin batch beach beard beast begin being bench berry bible birch
black blade blame blank blast blaze bleak blend bless blind blink block bloom
board boast bonus boost booth brain brand brass brave bread break breed brick
bride brief bring brisk broad brook broom brown brush build built bunch cabin
cable cameo canal candy canoe cargo carol carve cause cedar chain chair chalk
charm chart chase cheap cheat check cheek cheer chess chest chief child chill
china choir chord chose civic civil claim clamp clash clasp class clean clear
clerk click cliff climb cloak clock close cloth cloud clove clown coach coast
cocoa color couch cough could count court cover craft crane crash crate crawl
crazy cream creek crest cried crisp cross crowd crown crumb crust curve cycle
daily dairy daisy dance dealt debut delay depth diary dodge donor doubt dough
dozen draft drain drama drank dream dress dried drift drill drink drive drove
eagle early earth eaten ebony elbow elder elect elite email ember empty enemy
enjoy enter entry equal error essay event every exact exalt excel exist extra
fable faint fairy faith false fancy feast fence ferry fetch fever fiber field
fiery fifth fight final flame flash fleet flesh flint float flock flood floor
flora flour fluid flute foamy focus force forge forte forth found frame frank
fresh front frost fruit funny genre ghost giant given gleam globe glory glove
grace grade grain grand grant grape graph grasp grass grave graze great greed
green greet grief grill grind groan groom group grove grown guard guess guest
guide guild gully habit hardy hatch haven hazel heart heavy hedge hello hence
honey honor horse hotel house hover human humor hurry ideal image imply index
inbox inlet inner input irony ivory jelly jewel joint joker jolly judge juice
knack kneel knife knock known label labor laden lance lapse largo lasso latch
later laugh layer learn lease least leave ledge lemon level lever light lilac
limbo linen liver lobby local lodge logic loose lorry loyal lucky lunar lunch
lyric magic major maker mango maple march marsh match maybe mayor mercy merit
metal meter midst might miner minor minus mirth model moist money month moral
motor mound mount mouse mouth mover movie mural music naval navel needy nerve
never newer newly niche night noble noise north notch novel nudge nurse nylon
oasis occur ocean offer often olive onion opera orbit organ otter ought ounce
outer owing owner paint panel paper party paste patch pause peace peach pearl
pedal penny perch photo piano piece pilot pinch pitch pixel place plain plane
plant plate plaza plead plush poem poems point polar porch pouch pound power
press price pride prime print prior prism prize probe proof proud prove pulse
pupil purse quart queen query quest quick quiet quill quilt quirk quota quote
radio rally ranch range rapid ratio raven reach react ready realm rebel refer
reign relax relay remit renew repay reply rerun reset resin retro rhino rhyme
rider ridge rifle right rigid rinse rival river roast robin robot rocky rogue
roman rouge rough round route rover royal rugby ruler rumor rural saint salad
salon sandy satin sauce saved scale scalp scarf scene scent scoff scoop scope
score scout scrap scrub sedan sepia serif serve seven sever shade shady shaft
shake shale shall shame shape share shark sharp shawl shear sheep sheer sheet
shelf shell shift shine shiny shire shirt shoal shock shoot shore short shout
shown shrub siege sieve sight silly since sixth sixty skate skill skirt slate
sleek sleep slice slick slide slime sling slope slump small smart smash smell
smile smoke snack snail snake sneak snout snowy soapy sober solar solid solve
sonic sorry sound south space spade spare spark speak spear speed spell spend
spice spike spill spine spire spite splat split spoke spoon sport spout spray
spree sprig squad squat stack staff stage stain stair stake stale stalk stamp
stand stare stark start state steam steel steep steer stem stern stick stiff
still sting stink stock stone stood stool store storm story stove strap straw
stray strip stuck study stuff style sugar suite sunny super surge sweat sweep
sweet swell swift swing swirl sword syrup table taken tally talon tango taper
tarot taste teach tease teeth tempo tenor tense tepid thank theft theme there
thick thief thing think third those threw throw thumb tidal tiger tight timer
title toast today token tonic tooth topic torch total touch tough tower toxic
trace track trade trail train tramp treat trend trial tribe trick tried tripe
troop trout truce truck truly trunk trust truth tulip tumor tunic turbo tutor
twice twist ulcer ultra uncle under undue unfit union unite unity until upper
upset urban usage usher usual vague valet valid value valve vapor vault verge
verse video vigor villa vinyl viola viper virus visit vital vivid vocal vodka
vogue voice voter vowel wafer wagon waist waltz waste watch water weary weave
wedge weigh weird whale wheat wheel where which while whirl white whole widow
width wield wince windy wiser witty woken woman world worry worse worst worth
would wound woven wrath wreck wrist write wrong wrote yeast yield young youth
zebra zesty
dare dart dash daub dawn daze dear deaf deem deft defy deja dell delta demo dent
dime dire dirge ditch diver divot dodo doff doily doth dote dour dove drab drag
dram drat dray dread dregs dross drown drunk dryer duel duet duke dull duly dune
dung dupe dusk dwell dwelt dyer eager easel eaves ebbed eddy edgy eels eery eked
egret eider eject eking elope elude elves elope embed emcee endow ensue envoy
epoch equip erase erode erupt ether evade evens evoke ewer exert exile expel expo
extol fable fade fang fare fart fawn faze feat feed feel fend fern feud fief fig
fizz flab flag flap flaw flax flay flea fled flew flex flit flog flop flue flux
foal foam foil fold fond font fora fore fort foul four fowl foyer frail fray free
fret frisk frizz froth fund funk fuse fuss fuzz gads gaff gala gale gall game gape
garb gash gasp gaudy gaunt gauze gave gawk gaze gear geek gems gene genie germ
gild gill gilt gird girl gist glad glee glen glib glob glue glum gnat gnaw goad
goat goes gold golf gone gong good goof gore gory gosh gout gown grad graft grail
grate grave gravy graze greed grid grief grill grime grin grip grit groin groom
grope gross grove growl grub gruel guru gush gust guts guys hack haft hail hair
hale half halo halt hand hang hank hare hark harm harp hart hash hasp haste hatch
haul have hawk haze hazy heap hear heat heave heck heed heel heft heir helm herb
herd hero hewn hick hide hied high hike hind hint hire hive hoax hobo hock hoed
hoes hold hole holy home hone honk hood hoof hook hoop hoot hope horn hose host
hound hovel hover howl hued huff huge hulk hull hump hums hunk hunt hurl hush
husk hymn iamb icon idea idle idol iffy inch info inky into iota iris irks iron
isle itch item ivory jabs jade jail jamb jays jazz jean jeep jeer jell jerk jest
jets jibe jilt jinx jive jobs jock join joke jolt josh jots jowl joys judge juju
jump junk jury just jute keel keen keep kelp kept kern keto keys kick kids kiln
kilt kind king kink kiss kite kits kiwi knack knave knead knee knit knob knot
know knox koala kudos labs lace lack lacy lade lady laid lain lair lake lamb lame
lamp lance land lane lank lapse larch lard lark lash lass last late lath laud
lava lawn laze lazy lead leaf leak lean leap leek leer left legs lend lens lent
lept levy liar lice lick lids lied lien lieu life lift like lilt lily limb lime
limp line link lint lion lips lira lisp list lite live load loaf loam loan lobe
lock loco loft logo loin lone long look loom loon loop loot lord lore lorn lose
loss lost loud love luau luck lull lump lung lure lurk lush lust lute lynx lyre
mace made mage magi maid mail maim main make mako male mall malt mama mane mange
mango mania many maps mare mark marsh mart mash mask mass mast mate math matt
maul mauve maws maze mead meal mean meat meek meet meld melt memo mend menu mere
mesh mess mice mien mild mile milk mill mime mind mine mint mire miser mist mite
mitt moan moat mock mode mole molt monk mono mood moon moor moot mope mops more
morn moss most mote moth move mown much muck muff mule mull mums mumps mung muse
mush musk must mute mutt myth nail name nape nary nave navy neap near neat neck
need neon nerd nest nets news newt next nibs nice nick nine node nods noel none
nook noon norm nose nosy note noun nova nude nuke null numb oaf oak oar oat oaths
obey oboe odds odes odor ogle ogre oils oily oink okra oldie olive omen once onto
onus onyx ooze opal open opus oral orb ore organ oust oval oven over owed owes
owls owns pace pack pact pads page paid pail pain pair pale pall palm pane pang
pant papa pare park pars part pass past pate path pave pawn paws pays peak peal
pear peat peck peek peel peep peer pelt pane pens pent peon perch perk pert pest
pews pica pick pier pike pile pill pine ping pink pint pipe pita pith pity plod
ploy plow plud plug plum ply pock pods poem poet poke pole poll polo pomp pond
pony pooch pooh pool poor pope pore pork port pose posh post posy pour pout pram
prank pray prep prey prim prod prof prom prop prow prude pry pug puke pull pulp
puma pump punk puns punt pupa pups pure purr push puts putt pyre quad quay quell
quill quilt quip quirk quit quiz race rack racy raft rage raid rail rain rake ram
ramp rang rank rant rare rasp rate rave razor read real ream reap rear reed reef
reek reel rein rely rend rent rest rhea ribs rice rich rick ride rife rift rigs
rile rill rime rims rind ring rink riot ripe rise risk rite road roam roan roar
robe rock rode roil role roll romp rood roof rook room root rope rose rosy rote
rout rove rows ruby rude rued ruff rugs ruin rule rump rune rung runs runt ruse
rush rusk rust ruts sack safe saga sage said sail sake sale salt same sand sane
sang sank sari sash sate save sawn says scab scad scam scan scar scat seal seam
sear seat sect seed seek seem seen seep seer self sell semi send sent sept serf
sewn shad shag shah sham shed shim shin ship shod shoe shoo shop shot show shun
shut sick side sift sigh sign silk sill silo silt sine sing sink sins sips sire
site sits size skew skid skim skin skip skit slab slag slam slap slat slaw slay
sled slew slid slim slit slob sloe slog slop slot slow slug slum slur smog smug
snag snap snip snit snob snot snow snub snug soak soap soar sock soda sofa soft
soil sold sole solo some song soon soot sore sort soul soup sour sown soya spam
span spar spat spawn spec sped spew spin spit spot spud spun spur stab stag star
stay stem step stew stir stow stub stud stun stye suds sued suet suit sulk sumo
sump sums sung sunk sure surf swab swag swam swan swap swat sway swig swim swum
tabs tach tack taco tact tags tail take tale talk tall tame tamp tang tank tans
tape taps tard tare tarn taro tarp tart task tats taut teak teal team tear teas
teat teem teen teff tell temp tend tens tent term tern test text thaw thee them
then thew they thin thou thud thug tick tics tide tidy tied tier ties tiff tile
till tilt time tine ting tint tiny tips tire toad toed toes tofu toga toil toke
told tole toll tomb tome tone tong tons took tool toon toot tore torn tort toss
tote tots tour tout town tows toys tram trap tray tree trek trey trim trio trod
trot troy true tsar tsk tuba tube tuck tuff tuft tugs tuna tune turf turn tusk
tutu twig twin twit tyke type typo tyre udder ugly ulna umbra undo unit unto upon
urea urge urns used user uses vale vamp vane vary vase vast veal veer veil vein
veld vend vent verb very vest veto vial vibe vice vied vies view vile vine viol
visa vise void vole volt vote vows wack wade wads waft wage waif wail wain wait
wake wale walk wall wand wane want ward ware warm warn warp wars wart wary wash
wasp watt wave wavy waxy ways weak weal wean wear webs weds weed week weep weft
weir weld well welt wend went wept were west wets what when whet whey whim whip
whir whit whiz whoa whom whop wick wide wield wife wigs wild wile will wilt wily
wimp wind wine wing wink wino wins wipe wire wiry wise wish wisp wits wive woes
woke wold wolf womb wont wood woof wool word wore work worm worn wove wraps wren
writ yaks yale yams yank yard yarn yawn yaws yeah year yeas yell yelp yeti yews
yips yoga yoke yolk yore your yowl yuan yuck yule yurt zany zaps zeal zebu zest
zeta zinc zing zips zone zonk zoom zoos`
  .toUpperCase().split(/\s+/).filter(Boolean);

export const BONUS_WORDS = new Set(WORDS);
