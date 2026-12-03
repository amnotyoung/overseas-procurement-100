/* 엣지 그리기 — 노드 DOM 위치를 재서 SVG로 연결 */
function draw(){
  var board=document.getElementById('board'),svg=document.getElementById('edges');
  if(!board||!svg)return;
  var bb=board.getBoundingClientRect();
  if(!bb.width || !bb.height)return;
  svg.setAttribute('viewBox','0 0 '+board.scrollWidth+' '+board.scrollHeight);
  svg.setAttribute('width',board.scrollWidth); svg.setAttribute('height',board.scrollHeight);
  var cs=getComputedStyle(document.documentElement);
  var C={sequence:cs.getPropertyValue('--muted').trim(),
         message:cs.getPropertyValue('--info').trim(),
         loop:cs.getPropertyValue('--back').trim()};
  var BG=cs.getPropertyValue('--bg').trim();
  var d='<defs>';
  ['sequence','message','loop'].forEach(function(t){
    d+='<marker id="m-'+t+'" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">'
      +'<path d="M0 0 L8 4 L0 8 z" fill="'+C[t]+'"/></marker>';
  });
  d+='</defs>';
  var GAP=5;
  function rel(rc){return {x:rc.left-bb.left+board.scrollLeft, y:rc.top-bb.top+board.scrollTop,
                            r:rc.right-bb.left+board.scrollLeft, b:rc.bottom-bb.top+board.scrollTop,
                            w:rc.width, h:rc.height};}
  function box(id){
    var el=Array.prototype.find.call(
      board.querySelectorAll('.node'),function(node){return node.dataset.id===id;}
    );
    if(!el)return null; return rel(el.getBoundingClientRect());
  }

  /* 라우팅은 korea100studio의 거터 라우팅을 우리 그리드에 이식한 것이다.
     핵심: 카드를 지나야 하는 선은 카드가 없는 거터(행 하단·열 측면)로 우회한다.
     DOM에서 노드·행·열을 실측할 수 있어, 여러 직교 경로 후보를 만들고
     무관한 카드를 가장 적게 관통하는(동수면 가장 짧은) 것을 고른다. */

  // 장애물(모든 노드)과 거터(노드 없는 띠) 실측
  var OB=[];
  board.querySelectorAll('.node').forEach(function(el){ var r=box(el.dataset.id); r.id=el.dataset.id; OB.push(r); });
  // 단계 머리글과 각 행의 행위주체 셀도 텍스트 장애물이다. 카드만 피하면
  // 긴 회귀 라벨이 머리글 뒤로 올라가거나 행위주체명을 가릴 수 있다.
  var TB=[];
  board.querySelectorAll('.brow.head .bcell,.brow:not(.head) .bcell:first-child').forEach(function(el){
    var r=rel(el.getBoundingClientRect());
    if(r.w && r.h) TB.push(r);
  });
  var rowGut=[], colGut=[];
  board.querySelectorAll('.brow:not(.head)').forEach(function(el){ var r=rel(el.getBoundingClientRect());
    rowGut.push(r.y+9); rowGut.push(r.b-9); });
  var hc=board.querySelectorAll('.brow.head .bcell');
  for(var i=1;i<hc.length;i++){ var r=rel(hc[i].getBoundingClientRect()); colGut.push(r.x+11); colGut.push(r.r-11); }
  if(board.dataset.view==='features'){
    rowGut=[board.scrollHeight-10];
    colGut=[4,9,board.scrollWidth-4,board.scrollWidth-10];
    OB.forEach(function(o){
      rowGut.push(o.y-7,o.y-17,o.b+7,o.b+17);
      colGut.push(o.x-10,o.r+10);
    });
  }

  var obstacles=board.dataset.view?OB.concat(TB):OB;
  function segHit(ax,ay,bx,by,e1,e2){
    var n=0, M=3;
    for(var i=0;i<obstacles.length;i++){ var o=obstacles[i]; if(!board.dataset.view && (o.id===e1||o.id===e2)) continue;
      var L=o.x+M,R=o.r-M,T=o.y+M,B=o.b-M;
      if(Math.abs(ay-by)<0.5){ if(ay>T&&ay<B && Math.max(ax,bx)>L && Math.min(ax,bx)<R) n++; }
      else { if(ax>L&&ax<R && Math.max(ay,by)>T && Math.min(ay,by)<B) n++; }
    } return n;
  }
  // Separate routes sharing a corridor so distinct conditional destinations stay traceable.
  function sharedRun(a,b){
    var length=0, vertical=Math.abs(a.x-b.x)<.5;
    for(var seg of pathSegs){
      if(vertical && Math.abs(seg.x1-seg.x2)<.5 && Math.abs(seg.x1-a.x)<3)
        length+=Math.max(0,Math.min(Math.max(a.y,b.y),Math.max(seg.y1,seg.y2))-Math.max(Math.min(a.y,b.y),Math.min(seg.y1,seg.y2)));
      if(!vertical && Math.abs(seg.y1-seg.y2)<.5 && Math.abs(seg.y1-a.y)<3)
        length+=Math.max(0,Math.min(Math.max(a.x,b.x),Math.max(seg.x1,seg.x2))-Math.max(Math.min(a.x,b.x),Math.min(seg.x1,seg.x2)));
    }
    return length;
  }
  function uniq(pts){ return pts.filter(function(p,i){ return i===0 || Math.abs(p.x-pts[i-1].x)>0.5 || Math.abs(p.y-pts[i-1].y)>0.5; }); }
  function score(pts,e1,e2){ pts=uniq(pts); var p=0,l=0;
    for(var i=0;i<pts.length-1;i++){ p+=segHit(pts[i].x,pts[i].y,pts[i+1].x,pts[i+1].y,e1,e2);
      l+=Math.abs(pts[i].x-pts[i+1].x)+Math.abs(pts[i].y-pts[i+1].y);
      if(board.dataset.view) l+=5*sharedRun(pts[i],pts[i+1]); }
    return {pts:pts,p:p,l:l}; }

  function route(a,b,ed){
    var acx=a.x+a.w/2,acy=a.y+a.h/2,bcx=b.x+b.w/2,bcy=b.y+b.h/2, e1=ed.source,e2=ed.target, cs=[];
    if(board.dataset.view){
      function port(id,size){
        var attached=EDGES.filter(edge=>edge.source===id || edge.target===id);
        var slot=attached.indexOf(ed)-(attached.length-1)/2;
        return slot*Math.min(14,(size-14)/Math.max(1,attached.length-1));
      }
      acx+=port(e1,a.w); acy+=port(e1,a.h); bcx+=port(e2,b.w); bcy+=port(e2,b.h);
    }
    // 보완 회귀는 source 오른쪽 거터로 빠진 뒤 target 행의 위·아래 여백을
    // 거쳐 진입한다. target 중심 높이로 곧장 되돌리면 같은 행의 중간 카드를
    // 관통할 수 있으므로, 실측한 행 거터 후보를 장애물 수·길이로 비교한다.
    if(ed.type==='loop'&&ed.label){
      if(board.dataset.view==='features' && Math.abs(a.x-b.x)<1 && a.x>=10){
        var rail=a.x-8;
        var back=score([{x:a.x,y:acy},{x:rail,y:acy},{x:rail,y:bcy},{x:b.x,y:bcy}],e1,e2);
        if(back.p===0) return back;
      }
      var maxRight=Math.max(a.r,b.r), gx0=Math.min(board.scrollWidth-4,maxRight+28);
      var gxVals=[gx0,board.scrollWidth-4], loopCandidates=[];
      colGut.forEach(function(gx){if(gx>maxRight+10)gxVals.push(gx);});
      gxVals=gxVals.filter(function(gx,i){return gx>maxRight+6&&gxVals.indexOf(gx)===i;});
      var gyVals=rowGut.filter(function(gy){return gy<b.y-6||gy>b.b+6;});
      gxVals.forEach(function(gx){
        gyVals.forEach(function(gy){
          var above=gy<b.y;
          var tp={x:bcx,y:above?b.y:b.b};
          var pre={x:bcx,y:tp.y+(above?-GAP:GAP)};
          loopCandidates.push(score([
            {x:a.r,y:acy},{x:gx,y:acy},{x:gx,y:gy},{x:bcx,y:gy},pre,tp
          ],e1,e2));
        });
      });
      // 극단적으로 거터 후보가 없는 단일 행 보드에서도 선은 계속 표시한다.
      loopCandidates.push(score([
        {x:a.r,y:acy},{x:gx0,y:acy},{x:gx0,y:bcy},{x:b.r+GAP,y:bcy},{x:b.r,y:bcy}
      ],e1,e2));
      if(board.dataset.view) colGut.forEach(function(gx){
        if(gx>=Math.min(a.x,b.x)-3 && gx<=Math.max(a.r,b.r)+3)return;
        loopCandidates.push(score([{x:gx<a.x?a.x:a.r,y:acy},{x:gx,y:acy},{x:gx,y:bcy},
                                   {x:gx<b.x?b.x:b.r,y:bcy}],e1,e2));
      });
      loopCandidates.sort(function(x,y){return x.p-y.p||x.l-y.l;});
      return loopCandidates[0];
    }
    // 세로 계열 — a의 위/아래 변에서 나가 b의 위/아래 변으로
    var below=bcy>acy, sp={x:acx,y:below?a.b:a.y}, tp={x:bcx,y:below?b.y:b.b}, tg={x:tp.x,y:tp.y+(below?-GAP:GAP)};
    cs.push(score([sp,{x:sp.x,y:tg.y},tg,tp],e1,e2));                                   // 직선/L
    rowGut.forEach(function(my){ if(my>Math.min(sp.y,tp.y)+6&&my<Math.max(sp.y,tp.y)-6)   // 행 거터 크로스
      cs.push(score([sp,{x:sp.x,y:my},{x:tp.x,y:my},tg,tp],e1,e2)); });
    colGut.forEach(function(gx){                                                          // 열 측면 탈출
      var as={x:gx>acx?a.r:a.x,y:acy};
      cs.push(score([as,{x:gx,y:acy},{x:gx,y:tg.y},tg,tp],e1,e2)); });
    // 가로 계열 — a의 좌/우 변에서 나가 b의 좌/우 변으로
    var right=bcx>acx, sp2={x:right?a.r:a.x,y:acy}, tp2={x:right?b.x:b.r,y:bcy}, tg2={x:tp2.x+(right?-GAP:GAP),y:tp2.y};
    cs.push(score([sp2,{x:tg2.x,y:sp2.y},tg2,tp2],e1,e2));
    colGut.forEach(function(mx){ if(mx>Math.min(sp2.x,tp2.x)+6&&mx<Math.max(sp2.x,tp2.x)-6)
      cs.push(score([sp2,{x:mx,y:sp2.y},{x:mx,y:tp2.y},tg2,tp2],e1,e2)); });
    if(board.dataset.view) colGut.forEach(function(gx){
      if(gx>=Math.min(a.x,b.x)-3 && gx<=Math.max(a.r,b.r)+3) return;
      var sx=gx<a.x?a.x:a.r, tx=gx<b.x?b.x:b.r;
      cs.push(score([{x:sx,y:acy},{x:gx,y:acy},{x:gx,y:bcy},{x:tx,y:bcy}],e1,e2));
    });
    rowGut.forEach(function(gy){                                                          // 행 거터 우회
      var as={x:acx,y:gy>acy?a.b:a.y};
      cs.push(score([as,{x:acx,y:gy},{x:tg2.x,y:gy},tg2,tp2],e1,e2)); });
    cs=cs.filter(function(c){return c.pts.length>=2;});
    cs.sort(function(x,y){ return x.p-y.p || x.l-y.l; });
    return cs[0];
  }

  function rnd(v){return Math.round(v*10)/10;}
  function orthPath(pts){                    // 직교 경로 + 모서리 라운딩
    pts=uniq(pts); if(pts.length<2)return '';
    var d='M'+rnd(pts[0].x)+' '+rnd(pts[0].y);
    for(var i=1;i<pts.length-1;i++){
      var p=pts[i-1],c=pts[i],n=pts[i+1];
      var d1=Math.hypot(c.x-p.x,c.y-p.y)||1, d2=Math.hypot(n.x-c.x,n.y-c.y)||1, r=Math.min(7,d1/2,d2/2);
      d+=' L'+rnd(c.x-(c.x-p.x)/d1*r)+' '+rnd(c.y-(c.y-p.y)/d1*r);
      d+=' Q'+rnd(c.x)+' '+rnd(c.y)+' '+rnd(c.x+(n.x-c.x)/d2*r)+' '+rnd(c.y+(n.y-c.y)/d2*r);
    }
    var e=pts[pts.length-1]; return d+' L'+rnd(e.x)+' '+rnd(e.y);
  }

  var labelJobs=[],pathSegs=[],allArrows=[];
  var drawOrder=board.dataset.view ? EDGES.slice().sort((a,b)=>Number(b.type==='loop')-Number(a.type==='loop')) : EDGES;
  drawOrder.forEach(function(ed){
    var a=box(ed.source),b=box(ed.target); if(!a||!b)return;
    var t=ed.type||'sequence', rt=route(a,b,ed), pts=uniq(rt.pts);
    /* 라벨 배경이 남의 연결선을 덮어 선이 끊겨 보이는 것을 막으려면 모든
       연결선의 위치를 알아야 한다. 라벨 없는 엣지도 덮이면 똑같이 끊겨
       보이므로 전부 모은다. 엣지 객체 참조를 그대로 담아 자기 경로인지
       판정한다 — id 문자열 비교는 id가 없을 때 전부 자기 것이 된다. */
    for(var si=0;si<pts.length-1;si++)
      pathSegs.push({x1:pts[si].x,y1:pts[si].y,x2:pts[si+1].x,y2:pts[si+1].y,ed:ed});
    var tip=pts[pts.length-1];
    allArrows.push({x:tip.x-11,y:tip.y-11,r:tip.x+11,b:tip.y+11});
    d+='<path class="edge-path" data-edge-id="'+ed.id+'" d="'+orthPath(rt.pts)
      +'" fill="none" stroke="'+C[t]+'" stroke-width="1.5" opacity="'
      +(t==='sequence'?'.55':'.8')+'"'+(t!=='sequence'?' stroke-dasharray="4 3"':'')
      +' marker-end="url(#m-'+t+')"/>';
    if(board.dataset.view) d+='<path class="edge-hit" data-edge-id="'+ed.id+'" d="'+orthPath(rt.pts)+'" fill="none" stroke="transparent" stroke-width="12"/>';
    if(ed.label) labelJobs.push({ed:ed,rt:rt,color:C[t],sourceBox:a,targetBox:b});
  });
  svg.innerHTML=d;

  // 한 노드에서 순차선이 두 갈래 이상 나가면 그건 전이가 아니라 결정이다.
  // 그 라벨("상세평가 면제"/"상세평가 요구")이 없으면 왜 선이 갈라지는지
  // 읽을 수 없으므로, 갈림길의 순차 라벨은 접지 않고 상시 표시한다.
  var seqOut={};
  EDGES.forEach(function(x){ if((x.type||'sequence')==='sequence') seqOut[x.source]=(seqOut[x.source]||0)+1; });
  function isBranch(ed){ return (ed.type||'sequence')==='sequence' && seqOut[ed.source]>1; }

  // 보완·분기선은 긴 우회 경로를 쓰므로 먼저 라벨 자리를 확보한다.
  // 상시 표시되는 갈림길 라벨이 그다음, 접힌 순차 라벨이 마지막이다.
  // 최신 엔진의 안정 정렬로 원래 상대순서는 유지된다.
  labelJobs.sort(function(a,b){
    function tier(j){ var t=j.ed.type||'sequence'; return t!=='sequence'?0:(isBranch(j.ed)?1:2); }
    return tier(a)-tier(b);
  });

  /* 라벨은 경로와 별도 2차 배치한다. 실제 글자 폭을 잰 뒤 카드·화살촉·
     다른 라벨과 겹치지 않는 후보를 고르므로 세로선 중점에 긴 문구를
     얹어 카드 뒤로 잘리던 문제를 막는다. */
  var NS='http://www.w3.org/2000/svg', labelBoxes=[],leaderSegments=[];
  // 라벨 없는 엣지의 화살촉도 가려지면 안 되므로 전체 엣지 기준으로 둔다.
  var arrowBoxes=allArrows;
  function overlaps(a,b){return a.x<b.r&&a.r>b.x&&a.y<b.b&&a.b>b.y;}
  function overlapArea(a,b){
    return Math.max(0,Math.min(a.r,b.r)-Math.max(a.x,b.x))*
           Math.max(0,Math.min(a.b,b.b)-Math.max(a.y,b.y));
  }
  function labelCandidates(rt,w,h,sourceBox,targetBox){
    var pts=uniq(rt.pts),segs=[],fractions=[.5,.33,.67,.2,.8];
    // 인접 카드 사이 거터가 좁은 경우에도 카드 한 줄 밖까지 탐색한다.
    var sideOffsets=[3,7,19,31,43,55,71,87,103,119,135,151,167,183,199,215];
    for(var i=0;i<pts.length-1;i++){
      var a=pts[i],b=pts[i+1],horizontal=Math.abs(a.y-b.y)<.5;
      var length=Math.abs(a.x-b.x)+Math.abs(a.y-b.y);
      if(length>8) segs.push({a:a,b:b,horizontal:horizontal,length:length});
    }
    segs.sort(function(a,b){return (b.horizontal-a.horizontal)||b.length-a.length;});
    var out=[];
    if(rt.label) out.push({x:rt.label.x,y:rt.label.y,offset:0,anchor:rt.label});
    // 같은 행·열의 카드 사이 라벨은 카드 사이의 실제 연결선에 먼저 붙인다.
    // 그 자리가 막힐 때만 카드 바깥 후보를 써서 라벨이 고아처럼 멀어지지
    // 않으면서도 카드나 단계 제목 뒤에 가려지지 않게 한다.
    if(sourceBox&&targetBox){
      var sx=sourceBox.x+sourceBox.w/2,sy=sourceBox.y+sourceBox.h/2;
      var tx=targetBox.x+targetBox.w/2,ty=targetBox.y+targetBox.h/2;
      if(Math.abs(sy-ty)<=Math.max(sourceBox.h,targetBox.h)*.45){
        var left=sx<=tx?sourceBox:targetBox,right=sx<=tx?targetBox:sourceBox;
        var gapX=(left.r+right.x)/2;
        var attachY=(sy+ty)/2;
        for(var hi=0;hi<segs.length;hi++){
          var hs=segs[hi];
          if(hs.horizontal&&gapX>=Math.min(hs.a.x,hs.b.x)-.5&&gapX<=Math.max(hs.a.x,hs.b.x)+.5){
            attachY=hs.a.y; break;
          }
        }
        var hAnchor={x:gapX,y:attachY};
        out.push({x:gapX,y:Math.min(sourceBox.y,targetBox.y)-h/2-5,offset:4,anchor:hAnchor});
        out.push({x:gapX,y:Math.max(sourceBox.b,targetBox.b)+h/2+5,offset:8,anchor:hAnchor});
      }
      if(Math.abs(sx-tx)<=Math.max(sourceBox.w,targetBox.w)*.45){
        var top=sy<=ty?sourceBox:targetBox,bottom=sy<=ty?targetBox:sourceBox;
        var gapY=(top.b+bottom.y)/2;
        var attachX=(sx+tx)/2;
        for(var vi=0;vi<segs.length;vi++){
          var vs=segs[vi];
          if(!vs.horizontal&&gapY>=Math.min(vs.a.y,vs.b.y)-.5&&gapY<=Math.max(vs.a.y,vs.b.y)+.5){
            attachX=vs.a.x; break;
          }
        }
        var vAnchor={x:attachX,y:gapY};
        out.push({x:attachX+w/2+7,y:gapY,offset:2,anchor:vAnchor});
        out.push({x:attachX-w/2-7,y:gapY,offset:3,anchor:vAnchor});
        out.push({x:Math.min(sourceBox.x,targetBox.x)-w/2-7,y:gapY,offset:6,anchor:vAnchor});
        out.push({x:Math.max(sourceBox.r,targetBox.r)+w/2+7,y:gapY,offset:10,anchor:vAnchor});
      }
    }
    segs.forEach(function(seg){
      fractions.forEach(function(f){
        var x=seg.a.x+(seg.b.x-seg.a.x)*f,y=seg.a.y+(seg.b.y-seg.a.y)*f;
        // 빈 선 구간에는 흰 배경 라벨을 선 위에 직접 놓는다. 라벨과 선의
        // 소속관계가 가장 분명하고, 충돌 시에만 아래의 측면 후보로 밀린다.
        var anchor={x:x,y:y};
        out.push({x:x,y:y,offset:0,anchor:anchor});
        if(seg.horizontal){
          sideOffsets.forEach(function(gap){
            [-(h/2+gap),h/2+gap].forEach(function(o){
              out.push({x:x,y:y+o,offset:Math.abs(o),anchor:anchor});
            });
          });
        }else{
          sideOffsets.forEach(function(gap){
            [-(w/2+gap),w/2+gap].forEach(function(o){
              out.push({x:x+o,y:y,offset:Math.abs(o),anchor:anchor});
            });
          });
        }
      });
    });
    return out;
  }
  function candidateBox(p,w,h){
    return {x:p.x-w/2,y:p.y-h/2,r:p.x+w/2,b:p.y+h/2,w:w,h:h};
  }
  function leaderSegment(box,p){
    var anchor=p.anchor;
    if(!anchor)return null;
    var x2=Math.max(box.x,Math.min(anchor.x,box.r));
    var y2=Math.max(box.y,Math.min(anchor.y,box.b));
    if(Math.hypot(anchor.x-x2,anchor.y-y2)<=24)return null;
    return {x1:anchor.x,y1:anchor.y,x2:x2,y2:y2};
  }
  function segmentHitsBox(seg,o){
    // 테두리를 따라가는 선은 허용하되 카드·머리글·행위주체 셀 내부를
    // 통과하는 리더선은 source/target 구분 없이 후보 점수에 반영한다.
    var M=1.5,L=o.x+M,R=o.r-M,T=o.y+M,B=o.b-M;
    if(L>=R||T>=B)return false;
    var dx=seg.x2-seg.x1,dy=seg.y2-seg.y1,t0=0,t1=1;
    function clip(p,q){
      if(Math.abs(p)<.000001)return q>=0;
      var t=q/p;
      if(p<0){if(t>t1)return false;if(t>t0)t0=t;}
      else {if(t<t0)return false;if(t<t1)t1=t;}
      return true;
    }
    return clip(-dx,seg.x1-L)&&clip(dx,R-seg.x1)
      &&clip(-dy,seg.y1-T)&&clip(dy,B-seg.y1)&&t1>=t0;
  }
  function segmentCoverLength(s,box){
    // 직교 세그먼트가 라벨 박스에 가려지는 길이. route()의 점은 전부 직교라
    // 나눗셈 없이 겹친 구간 길이만 재면 된다. 테두리에 스치는 선은 제외한다.
    var M=1;
    if(Math.abs(s.y1-s.y2)<.5){
      if(s.y1<=box.y+M||s.y1>=box.b-M)return 0;
      return Math.max(0,Math.min(Math.max(s.x1,s.x2),box.r)-Math.max(Math.min(s.x1,s.x2),box.x));
    }
    if(Math.abs(s.x1-s.x2)<.5){
      if(s.x1<=box.x+M||s.x1>=box.r-M)return 0;
      return Math.max(0,Math.min(Math.max(s.y1,s.y2),box.b)-Math.max(Math.min(s.y1,s.y2),box.y));
    }
    return 0;
  }
  function labelPenalty(box,p,own,limit){
    var score=p.offset||0;
    if(limit===undefined)limit=Infinity;
    if(box.x<4)score+=(4-box.x)*100000;
    if(box.y<4)score+=(4-box.y)*100000;
    if(box.r>board.scrollWidth-4)score+=(box.r-board.scrollWidth+4)*100000;
    if(box.b>board.scrollHeight-4)score+=(box.b-board.scrollHeight+4)*100000;
    if(score>=limit)return score;
    OB.forEach(function(o){
      var padded={x:o.x-6,y:o.y-6,r:o.r+6,b:o.b+6};
      if(overlaps(box,padded))score+=1000000+overlapArea(box,padded)*1000;
    });
    if(score>=limit)return score;
    TB.forEach(function(o){
      var padded={x:o.x-4,y:o.y-4,r:o.r+4,b:o.b+4};
      if(overlaps(box,padded))score+=1000000+overlapArea(box,padded)*1000;
    });
    if(score>=limit)return score;
    /* 남의 연결선을 덮으면 그 선이 끊어져 보인다. 가린 길이에 비례해 매긴다 —
       수직 교차는 라벨 높이(~18px)만 가려 점선처럼 보이지만, 평행하게 얹히면
       라벨 폭 전체가 사라져 "선이 끊겼다"로 읽힌다. 자기 경로 위에 얹는 것은
       라벨과 선의 소속을 분명히 하려는 의도된 배치이므로 제외한다. */
    pathSegs.forEach(function(s){
      if(s.ed===own)return;
      var cov=segmentCoverLength(s,box);
      if(cov>2)score+=80000+cov*5000;
    });
    if(score>=limit)return score;
    arrowBoxes.forEach(function(o){if(overlaps(box,o))score+=250000+overlapArea(box,o)*100;});
    labelBoxes.forEach(function(o){if(overlaps(box,o))score+=750000+overlapArea(box,o)*1000;});
    var leader=leaderSegment(box,p);
    if(leader){
      // 일반 거리 점수와 화살촉 패널티보다 크게 두되 라벨·카드 겹침보다는
      // 낮게 두어, 카드 내부를 가로지르는 리더선보다 빈 거터를 우선한다.
      OB.forEach(function(o){if(segmentHitsBox(leader,o))score+=500000;});
      TB.forEach(function(o){if(segmentHitsBox(leader,o))score+=500000;});
      labelBoxes.forEach(function(o){if(segmentHitsBox(leader,o))score+=500000;});
    }
    // 현재 라벨도 앞서 확정된 리더선을 덮지 않게 하여 어느 연결선의
    // 설명인지 시각적으로 뒤바뀌는 일을 막는다.
    leaderSegments.forEach(function(seg){if(segmentHitsBox(seg,box))score+=500000;});
    return score;
  }
  var captions=board.closest('.feature-map')?.querySelector('.edge-captions');
  captions?.replaceChildren();
  labelJobs.forEach(function(job){
    var group=document.createElementNS(NS,'g'); group.setAttribute('class','edge-label-group');
    group.setAttribute('data-edge-id',job.ed.id);
    group.setAttribute('data-edge-kind',isBranch(job.ed)?'sequence-branch':(job.ed.type||'sequence'));
    group.setAttribute('data-edge-source',job.ed.source);
    group.setAttribute('data-edge-target',job.ed.target);
    var bg=document.createElementNS(NS,'rect'); bg.setAttribute('class','edge-label-bg');
    bg.setAttribute('rx','4'); bg.setAttribute('fill',BG); bg.setAttribute('fill-opacity','.96');
    var txt=document.createElementNS(NS,'text'); txt.setAttribute('class','edge-label');
    txt.setAttribute('x','0'); txt.setAttribute('y','0'); txt.setAttribute('text-anchor','middle');
    txt.setAttribute('dominant-baseline','central'); txt.setAttribute('fill',job.color);
    txt.setAttribute('font-size','10'); txt.setAttribute('font-weight','700');
    txt.style.visibility='hidden'; txt.textContent=job.ed.label;
    var title=document.createElementNS(NS,'title'); title.textContent=txt.textContent;
    group.appendChild(bg); group.appendChild(txt); group.appendChild(title); svg.appendChild(group);
    var measured=txt.getBBox(),w=Math.max(measured.width,txt.getComputedTextLength())+7;
    var h=Math.max(measured.height,12)+5;
    var candidates=labelCandidates(job.rt,w,h,job.sourceBox,job.targetBox);
    /* 점수는 offset에 음이 아닌 패널티만 더하므로 score >= offset 이 늘 성립한다.
       offset 오름차순으로 보면 bestScore <= 현재 offset 인 순간 남은 후보는
       전부 개선 불가다. 후보 수백 개 중 대개 수십 개만 평가하고 끝난다. */
    candidates.sort(function(x,y){return (x.offset||0)-(y.offset||0);});
    var best=null,bestScore=Infinity;
    for(var ci=0;ci<candidates.length;ci++){
      var p=candidates[ci];
      if(bestScore<=(p.offset||0))break;
      var b=candidateBox(p,w,h),s=labelPenalty(b,p,job.ed,bestScore);
      if(s<bestScore){best={p:p,box:b};bestScore=s;}
    }
    if(!best){
      var first=uniq(job.rt.pts)[0]; best={p:{x:first.x,y:first.y,anchor:first},box:candidateBox(first,w,h)};
    }
    if(captions && [...OB,...TB,...labelBoxes].some(o=>overlapArea(best.box,o)>3)){
      var note=document.createElement('button');
      note.type='button'; note.className='btn'; note.dataset.mapEdge=job.ed.id;
      note.dataset.kind=group.dataset.edgeKind; note.dataset.source=job.ed.source; note.dataset.target=job.ed.target;
      var first=board.querySelector('[data-id="'+job.ed.source+'"] .nm').textContent;
      var last=board.querySelector('[data-id="'+job.ed.target+'"] .nm').textContent;
      note.textContent=first+' → '+last+' · '+job.ed.label;
      captions.append(note); group.remove(); return;
    }
    var lead=leaderSegment(best.box,best.p);
    if(lead){
      var leader=document.createElementNS(NS,'line');
      leader.setAttribute('class','edge-label-leader');
      leader.setAttribute('x1',rnd(lead.x1)); leader.setAttribute('y1',rnd(lead.y1));
      leader.setAttribute('x2',rnd(lead.x2)); leader.setAttribute('y2',rnd(lead.y2));
      leader.setAttribute('stroke',job.color); leader.setAttribute('stroke-width','1');
      leader.setAttribute('stroke-dasharray','2 2'); leader.setAttribute('opacity','.55');
      group.insertBefore(leader,bg);
      leaderSegments.push(lead);
    }
    labelBoxes.push(best.box);
    bg.setAttribute('x',rnd(best.box.x)); bg.setAttribute('y',rnd(best.box.y));
    bg.setAttribute('width',rnd(w)); bg.setAttribute('height',rnd(h));
    bg.setAttribute('stroke',job.color); bg.setAttribute('stroke-opacity','.18');
    txt.setAttribute('x',rnd(best.p.x)); txt.setAttribute('y',rnd(best.p.y));
    /* 패널티로도 못 피한 겹침이 남으면 불투명 사각형을 고집하지 않는다.
       배경을 낮추고 글자 획 주변만 배경색으로 둘러(헤일로) 선이 라벨 뒤로
       이어져 보이게 한다. 지도 라벨의 표준 기법이며, 가리는 면적이 사각형
       전체에서 글자 윤곽으로 줄어 "선이 끊겼다"로 읽히지 않는다. */
    var residual=0;
    pathSegs.forEach(function(s){ if(s.ed!==job.ed) residual+=segmentCoverLength(s,best.box); });
    if(residual>2){
      bg.setAttribute('fill-opacity','.55');
      txt.setAttribute('paint-order','stroke');
      txt.setAttribute('stroke',BG); txt.setAttribute('stroke-width','3');
      txt.setAttribute('stroke-linejoin','round');
      group.setAttribute('data-covers',rnd(residual));
    }
    txt.style.visibility='visible';
  });
  if(board.dataset.selected) peek(board.dataset.selected,true);
}

/* 인접 카드 강조와 숨긴 순차 라벨 노출을 한 곳에서 처리한다. focus·blur를 함께
   걸어 마우스 없이 Tab만으로도 같은 정보에 닿게 한다 — 카드는 button이라 원래
   포커스를 받는데 지금까지 hover에만 반응해 키보드에서는 강조가 동작하지 않았다. */
function peek(id,on){
  var board=document.getElementById('board');
  if(!on && board?.dataset.selected){id=board.dataset.selected;on=true;}
  var rel={};rel[id]=1;
  EDGES.forEach(function(x){if(x.source===id)rel[x.target]=1;if(x.target===id)rel[x.source]=1;});
  var traced=new Set();
  if(on && board?.dataset.selected===id){
    // Walk each direction independently; a sibling branch is not a predecessor.
    for(var from of ['source','target']){
      var to=from==='source'?'target':'source', pending=[id], seen=new Set(pending);
      while(pending.length){
        var node=pending.pop();
        for(var edge of EDGES){
          if(edge[from]!==node)continue;
          traced.add(edge.id);rel[edge[to]]=1;
          if(!seen.has(edge[to])){seen.add(edge[to]);pending.push(edge[to]);}
        }
      }
    }
  }
  document.querySelectorAll('.node').forEach(function(o){o.classList.toggle('dim',on&&!rel[o.dataset.id])});
  var sv=document.getElementById('edges'); if(!sv)return;
  board?.closest('.feature-map')?.querySelectorAll('.edge-captions button').forEach(function(button){
    button.classList.toggle('lit',Boolean(on && (button.dataset.source===id || button.dataset.target===id)));
  });
  if(board?.dataset.view) sv.querySelectorAll('.edge-path').forEach(function(path){
    var edge=EDGES.find(function(e){return e.id===path.dataset.edgeId;});
    var related=edge && (edge.source===id || edge.target===id);
    path.classList.toggle('map-related',Boolean(on && related));
    path.classList.toggle('map-muted',Boolean(on && !related && !traced.has(path.dataset.edgeId)));
  });
  sv.querySelectorAll('.edge-label-group').forEach(function(g){
    var adjacent=g.getAttribute('data-edge-source')===id || g.getAttribute('data-edge-target')===id;
    g.classList.toggle('lit', on && adjacent);
    if(board?.dataset.view) g.classList.toggle('map-muted',Boolean(on && !adjacent && !traced.has(g.dataset.edgeId)));
  });
}
document.querySelectorAll('.node').forEach(function(b){
  b.addEventListener('mouseenter',function(){peek(b.dataset.id,true)});
  b.addEventListener('focus',function(){peek(b.dataset.id,true)});
  b.addEventListener('mouseleave',function(){peek(b.dataset.id,false)});
  b.addEventListener('blur',function(){peek(b.dataset.id,false)});
});
var _all=document.getElementById('labelall');
if(_all) _all.addEventListener('change',function(){
  var bd=document.getElementById('board');
  if(bd) bd.classList.toggle('show-all-labels',this.checked);
  bd?.closest('.feature-map')?.classList.toggle('all-conditions',this.checked);
});
// 리사이즈는 연속으로 쏟아지므로 프레임당 한 번으로 모은다.
var _raf=0;
function redraw(){ if(_raf)return; _raf=requestAnimationFrame(function(){_raf=0;draw();}); }
addEventListener('load',draw); addEventListener('resize',redraw);
if(document.fonts&&document.fonts.ready) document.fonts.ready.then(draw);
new MutationObserver(redraw).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
