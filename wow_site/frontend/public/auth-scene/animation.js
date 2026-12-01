// Original corrected interface + the user's own 8-frame painted cat atlas.
export function createCatMotion(){
 const W=1536,H=1024,CYCLE=.8,FRAME_COUNT=8;
 const frameRects=[{"x":42,"y":180,"w":249,"h":417,"anchorX":130.162,"anchorY":233.605},{"x":310,"y":184,"w":253,"h":406,"anchorX":132.473,"anchorY":228.878},{"x":580,"y":188,"w":248,"h":408,"anchorX":127.007,"anchorY":225.209},{"x":842,"y":186,"w":251,"h":408,"anchorX":131.073,"anchorY":227.285},{"x":1107,"y":193,"w":247,"h":383,"anchorX":127.811,"anchorY":220.391},{"x":1368,"y":195,"w":253,"h":396,"anchorX":132.017,"anchorY":217.895},{"x":1638,"y":195,"w":253,"h":397,"anchorX":132.656,"anchorY":218.338},{"x":1913,"y":194,"w":246,"h":399,"anchorX":128.382,"anchorY":219.468}];
 const anchors=frameRects.map(f=>[f.anchorX,f.anchorY]);
 const erasePath='M408 580 Q418 569 433 575 Q455 580 467 604 Q478 625 483 657 Q486 674 499 685 Q518 678 537 681 L541 672 Q535 661 541 648 L548 639 L549 624 Q551 615 556 622 L568 635 Q588 630 601 636 L616 625 Q622 619 623 632 L624 654 Q631 664 631 678 Q629 693 618 702 Q621 720 616 750 Q614 771 605 791 L597 813 Q596 819 599 825 Q604 834 595 837 Q584 841 577 834 Q573 827 574 816 L572 805 L570 816 Q573 825 566 829 Q558 833 552 825 L551 814 L546 833 Q543 845 545 854 Q553 863 547 869 Q537 876 524 871 Q518 870 515 861 L507 841 L505 831 L496 812 Q487 815 485 824 L488 843 Q493 854 491 864 Q488 873 479 875 Q470 876 464 869 Q457 862 458 850 L458 826 L456 810 Q452 791 456 774 Q454 750 462 731 L467 716 Q451 707 444 688 Q436 669 432 648 L426 624 Q421 611 411 606 Q400 600 406 586 Z';
 const clamp=v=>Math.max(0,Math.min(1,v));const ease=v=>{v=clamp(v);return v*v*v*(v*(v*6-15)+10)};
 const canvas=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c;};
 const load=src=>new Promise((resolve,reject)=>{const i=new Image();i.onload=()=>resolve(i);i.onerror=()=>reject(new Error('無法載入動畫圖片'));i.src=src;});
 let ctx,closed,background,frames=[],request=0,playing=false,catGone=false;
 function frameState(time){const phase=((time/CYCLE)%1+1)%1*FRAME_COUNT,index=Math.floor(phase);return {index,next:(index+1)%FRAME_COUNT,blend:phase-index};}
 // Keep the connected cat silhouette; discard detached atlas fragments.
 function cleanFrame(g){const image=g.getImageData(0,0,320,400),data=image.data,N=320*400,labels=new Uint16Array(N),queue=new Int32Array(N);let label=0,best=0,bestCount=0;
  // Erase only edge-connected near-white background, preserving enclosed white fur.
  const seen=new Uint8Array(N);let bgHead=0,bgTail=0;
  function visitWhite(p){if(p<0||p>=N||seen[p])return;seen[p]=1;const i=p*4;if(!data[i+3]||Math.min(data[i],data[i+1],data[i+2])>=215){queue[bgTail++]=p;}}
  for(let x=0;x<320;x++){visitWhite(x);visitWhite(399*320+x);}for(let y=0;y<400;y++){visitWhite(y*320);visitWhite(y*320+319);}
  while(bgHead<bgTail){const p=queue[bgHead++],x=p%320;data[p*4+3]=0;if(x>0)visitWhite(p-1);if(x<319)visitWhite(p+1);visitWhite(p-320);visitWhite(p+320);}

  for(let seed=0;seed<N;seed++){if(labels[seed]||data[seed*4+3]<40)continue;label++;let head=0,tail=1;queue[0]=seed;labels[seed]=label;while(head<tail){const p=queue[head++],x=p%320,y=Math.floor(p/320);for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){if(!dx&&!dy)continue;const xx=x+dx,yy=y+dy;if(xx<0||xx>=320||yy<0||yy>=400)continue;const n=yy*320+xx;if(!labels[n]&&data[n*4+3]>=40){labels[n]=label;queue[tail++]=n;}}}if(tail>bestCount){bestCount=tail;best=label;}}
  for(let p=0;p<N;p++){if(labels[p]===best)continue;let near=false;const x=p%320,y=Math.floor(p/320);if(data[p*4+3]&&data[p*4+3]<40)for(let dy=-1;dy<=1&&!near;dy++)for(let dx=-1;dx<=1;dx++){const xx=x+dx,yy=y+dy;if(xx>=0&&xx<320&&yy>=0&&yy<400&&labels[yy*320+xx]===best){near=true;break;}}if(!near)data[p*4+3]=0;}g.putImageData(image,0,0);
 }
 function buildFrames(atlas){frames=[];const scale=.73;for(const box of frameRects){const frame=canvas(320,400),g=frame.getContext('2d');g.imageSmoothingQuality='high';g.drawImage(atlas,box.x,box.y,box.w,box.h,160-box.anchorX*scale,210-box.anchorY*scale,box.w*scale,box.h*scale);try{cleanFrame(g);}catch{}frames.push(frame);}}
 // One complete pose at a time. Never blend two sets of paws.
 function sprite(time){return frames[frameState(time).index];}
 async function init(output){ctx=output.getContext('2d',{alpha:false});ctx.imageSmoothingQuality='high';const images=await Promise.all(['/auth-scene/assets/closed-original.png','/auth-scene/assets/success-original.png','/auth-scene/assets/empty-cat-patch.png','/auth-scene/assets/walk-cycle.png'].map(load));closed=images[0];buildFrames(images[3]);background=canvas(W,H);const bg=background.getContext('2d');bg.drawImage(images[1],0,0,W,H);const mask=canvas(W,H),m=mask.getContext('2d'),path=new Path2D(erasePath);m.fillStyle='#fff';m.strokeStyle='#fff';m.lineWidth=34;m.lineJoin='round';m.fill(path);m.stroke(path);const feather=canvas(W,H),f=feather.getContext('2d');f.filter='blur(4px)';f.drawImage(mask,0,0);m.clearRect(0,0,W,H);m.drawImage(feather,0,0);m.globalCompositeOperation='source-in';m.drawImage(images[2],0,0,W,H);bg.drawImage(mask,0,0);ctx.drawImage(closed,0,0,W,H);return true;}
 function catOpacity(progress){if(catGone||progress>=.985){catGone=true;return 0;}return 1-ease((progress-.86)/.125);}
 // Tie pose progression to distance, with short acceleration/deceleration ramps.
 function advanceProgress(t){t=clamp(t);const ramp=.12;if(t<ramp)return t*t/(2*ramp*(1-ramp));if(t>1-ramp)return 1-(1-t)*(1-t)/(2*ramp*(1-ramp));return (t-ramp/2)/(1-ramp);}
 function motionAt(progress){const p=clamp(progress);return {x:550+90*p,y:750-135*p,scale:1-.48*p,poseTime:p*3*CYCLE};}
 function render(progress,openAmount,walkTime){ctx.globalAlpha=1;ctx.drawImage(background,0,0);const opacity=catOpacity(progress);if(opacity>0){ctx.save();ctx.globalAlpha=opacity;const motion=motionAt(progress);ctx.translate(motion.x,motion.y);ctx.scale(motion.scale,motion.scale);ctx.drawImage(sprite(motion.poseTime),-160,-210);ctx.restore();}if(openAmount<1){ctx.globalAlpha=1-openAmount;ctx.drawImage(closed,0,0);ctx.globalAlpha=1;}}
 function play({onDone,onProgress,reduced=false}={}){if(playing)return;playing=true;catGone=false;let start;const duration=reduced?300:4050;function tick(now){if(!playing)return;if(start===undefined)start=now;const elapsed=now-start,progress=reduced?ease(elapsed/duration):advanceProgress((elapsed-850)/3000);render(progress,ease(elapsed/(reduced?120:850)),Math.max(0,(elapsed-850)/1000));onProgress?.(clamp(elapsed/duration));if(elapsed<duration)request=requestAnimationFrame(tick);else{playing=false;catGone=true;ctx.globalAlpha=1;ctx.drawImage(background,0,0);onDone?.();}}request=requestAnimationFrame(tick);}
 function reset(){cancelAnimationFrame(request);playing=false;catGone=false;ctx?.clearRect(0,0,W,H);}
 return {init,play,reset,frameState,anchors,catOpacity,advanceProgress,motionAt};
}
