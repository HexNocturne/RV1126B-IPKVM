#include <vector>
#include <cmath>
#include <algorithm>
extern "C" double solveCell(int n,int nz,double h,const double* z,const double* eps,const signed char* code,int mode,double* result){
 const int S=n*n,N=S*nz;
 std::vector<double> v(N),gx(nz),gz(nz),den(nz);
 for(int k=0;k<nz-1;k++){
    double d=z[k+1]-z[k];gz[k]=eps[k]*h*h/d;
    gx[k]+=eps[k]*d*.5;gx[k+1]+=eps[k]*d*.5;
 }
 for(int k=0;k<nz;k++)den[k]=1/(4*gx[k]+gz[k]+(k?gz[k-1]:0));
 for(int i=0;i<N;i++)if(code[i]>0)v[i]=code[i]==1?.5:.5*mode;
 double r=1;int count=0;
 for(;count<1800 && r>2e-6;count++){
   double peak=0;
   for(int k=0;k<nz;k++){
    double g=gx[k],a=k?gz[k-1]:0,b=gz[k],w=1.77*den[k];
    for(int y=0;y<n;y++){
      int i=k*S+y*n;
      for(int x=0;x<n;x++,i++)if(code[i]<0){
       double u=v[i],d=g*((x?v[i-1]:u)+(x<n-1?v[i+1]:u)+(y?v[i-n]:u)+(y<n-1?v[i+n]:u)-4*u);
       if(k)d+=a*(v[i-S]-u);
       if(k<nz-1)d+=b*(v[i+S]-u);
       d*=w; v[i]=u+d;peak=std::max(peak,std::abs(d));
      }
    }
   }
   r=peak;
 }
 double energy=0;
 for(int k=0;k<nz;k++)for(int y=0;y<n;y++)for(int x=0;x<n;x++){
   int i=k*S+y*n+x;
   auto sq=[](double t){return t*t;};
   if(x)energy+=gx[k]*sq(v[i]-v[i-1]);
   if(y)energy+=gx[k]*sq(v[i]-v[i-n]);
   if(k)energy+=gz[k-1]*sq(v[i]-v[i-S]);
 }
 result[0]=r;result[1]=count;
 return energy*.0088541878128;
}
