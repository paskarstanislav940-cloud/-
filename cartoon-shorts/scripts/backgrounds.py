import torch,time,gc,os
from diffusers import Flux2KleinPipeline
torch.set_num_threads(4)
R='black-forest-labs/FLUX.2-klein-4B'
ST=" 2D cartoon animation background art, bold dark outlines, rich painterly shading, soft volumetric light, vibrant saturated colors, highly detailed, polished YouTube animated shorts style. Vertical composition. No people, no characters, no text, no letters."
P={
'yard':"Courtyard of an old Soviet five-storey panel apartment block in winter on a bright frosty day, beige walls, balconies, windows with a few warm lights, icicles, snow on roofs, snow-covered fir trees on the right, a small wooden fence, big empty flat snowy ground filling the lower third of the picture."+ST,
'night':"The same courtyard of an old Soviet five-storey panel apartment block in deep winter night during a snowfall, dark blue sky with a moon, many warm orange glowing windows, a street lamp casting a cone of yellow light, snow-covered fir trees on the right, big empty flat snowy ground filling the lower third of the picture."+ST,
'metal':"Extreme close-up macro view of a frozen metal surface like a fantastic icy landscape: jagged blue steel hills covered with sharp glittering frost crystals and icicles, cold cyan glow, dark blue empty background in the upper half."+ST,
'park':"Snowy city park alley in winter on a sunny day, snow-covered trees with blue shadows, street lamps, low fence, distant apartment blocks, big empty flat snowy ground filling the lower third of the picture."+ST,
'door':"Entrance of an old Russian apartment block in winter, a brown metal door with an intercom, concrete canopy with icicles, brick wall, mailbox, snowdrifts on both sides, warm lamp above the door, seen straight from the front."+ST,
'slide':"Winter playground, a big shiny metal slide with red side rails and a ladder stands on the right side, its polished steel chute coming down towards the lower left, snow-covered courtyard with apartment blocks behind, bright day, big empty flat snowy ground in the lower third."+ST,
'warm':"Abstract cozy warm orange and red background like the inside of a glowing furnace, soft swirling heat waves, floating sparks, radial light from the center, simple and uncluttered."+ST,
'wood':"Close-up of warm wooden planks with beautiful grain and knots filling the picture, a bit of snow on the edges, cozy golden light."+ST,
}
P={k:v for k,v in P.items() if not os.path.exists(f'bg/{k}.png')}
p=Flux2KleinPipeline.from_pretrained(R,transformer=None,vae=None,torch_dtype=torch.bfloat16);t=time.time();E={}
with torch.no_grad():
    for k,v in P.items(): E[k]=p.encode_prompt(prompt=v,device='cpu',num_images_per_prompt=1,max_sequence_length=512)[0];print('enc',k,round(time.time()-t),flush=True)
del p;gc.collect()
p=Flux2KleinPipeline.from_pretrained(R,text_encoder=None,tokenizer=None,torch_dtype=torch.bfloat16)
for k,e in E.items():
    t=time.time();im=p(prompt_embeds=e,height=1360,width=768,num_inference_steps=4,guidance_scale=1.0,generator=torch.Generator().manual_seed(7)).images[0];im.save(f'bg/{k}.png');print('img',k,round(time.time()-t),flush=True)
