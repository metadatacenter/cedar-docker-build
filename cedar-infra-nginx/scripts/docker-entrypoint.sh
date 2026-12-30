#!/bin/bash
set -e

echo "Creating log folders"
cd "${LOGDIR}"
mkdir -p nginx-global

mkdir -p nginx-artifact
mkdir -p nginx-auth
mkdir -p nginx-bridge
mkdir -p nginx-group
mkdir -p nginx-messaging
mkdir -p nginx-monitor
mkdir -p nginx-open
mkdir -p nginx-repo
mkdir -p nginx-resource
mkdir -p nginx-terminology
mkdir -p nginx-user
mkdir -p nginx-worker 

mkdir -p nginx-frontend-cedar
mkdir -p nginx-frontend-content
mkdir -p nginx-frontend-monitoring
mkdir -p nginx-frontend-openview
mkdir -p nginx-frontend-bridging
mkdir -p nginx-frontend-workspace
mkdir -p nginx-frontend-designer
mkdir -p nginx-frontend-shared


echo "Executing sed"
echo "Using CEDAR_HOST                     :${CEDAR_HOST}"
echo "Using CEDAR_MICROSERVICE_HOST        :${CEDAR_MICROSERVICE_HOST}"
echo "Using CEDAR_KEYCLOAK_HOST            :${CEDAR_KEYCLOAK_HOST}"
echo "Using CEDAR_FRONTEND_EDITOR_HOST     :${CEDAR_FRONTEND_EDITOR_HOST}"
echo "Using CEDAR_FRONTEND_CONTENT_HOST    :${CEDAR_FRONTEND_CONTENT_HOST}"
echo "Using CEDAR_FRONTEND_OPENVIEW_HOST   :${CEDAR_FRONTEND_OPENVIEW_HOST}"
echo "Using CEDAR_FRONTEND_MONITORING_HOST :${CEDAR_FRONTEND_MONITORING_HOST}"
echo "Using CEDAR_FRONTEND_BRIDGING_HOST   :${CEDAR_FRONTEND_BRIDGING_HOST}"
echo "Using CEDAR_FRONTEND_WORKSPACE_HOST  :${CEDAR_FRONTEND_WORKSPACE_HOST}"
echo "Using CEDAR_FRONTEND_DESIGNER_HOST   :${CEDAR_FRONTEND_DESIGNER_HOST}"

for filename in /etc/nginx/conf.d/*inc.conf; do
  sed -i 's/<cedar.CEDAR_HOST>/'${CEDAR_HOST}'/g' $filename
  sed -i 's/<cedar.CEDAR_MICROSERVICE_HOST>/'${CEDAR_MICROSERVICE_HOST}'/g' $filename
done

sed -i 's/<cedar.CEDAR_KEYCLOAK_HOST>/'${CEDAR_KEYCLOAK_HOST}'/g' /etc/nginx/conf.d/server-auth.inc.conf

sed -i 's/<cedar.CEDAR_FRONTEND_EDITOR_HOST>/'${CEDAR_FRONTEND_EDITOR_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf
sed -i 's/<cedar.CEDAR_FRONTEND_CONTENT_HOST>/'${CEDAR_FRONTEND_CONTENT_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf
sed -i 's/<cedar.CEDAR_FRONTEND_OPENVIEW_HOST>/'${CEDAR_FRONTEND_OPENVIEW_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf
sed -i 's/<cedar.CEDAR_FRONTEND_MONITORING_HOST>/'${CEDAR_FRONTEND_MONITORING_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf
sed -i 's/<cedar.CEDAR_FRONTEND_BRIDGING_HOST>/'${CEDAR_FRONTEND_BRIDGING_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf
sed -i 's/<cedar.CEDAR_FRONTEND_WORKSPACE_HOST>/'${CEDAR_FRONTEND_WORKSPACE_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf
sed -i 's/<cedar.CEDAR_FRONTEND_DESIGNER_HOST>/'${CEDAR_FRONTEND_DESIGNER_HOST}'/g' /etc/nginx/conf.d/frontend-*.inc.conf

# When the container network namespace permits unprivileged binding of ports 80/443
# (net.ipv4.ip_unprivileged_port_start<=80), also listen on 80 and 443 so in-network
# cedarnet callers reaching CEDAR_NGINX_HOST:443 (microservices JWKS, admin-tool,
# and in-network REST gates) work directly without host hairpinning.
unpriv_start=1024
if [ -r /proc/sys/net/ipv4/ip_unprivileged_port_start ]; then
  unpriv_start=$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start)
fi
if [ "${unpriv_start}" -le 80 ] 2>/dev/null; then
  printf 'listen               80;\n' > /etc/nginx/cedar/inc/listen-http-compat.conf
  printf 'listen               443 ssl;\n' > /etc/nginx/cedar/inc/listen-https-compat.conf
else
  : > /etc/nginx/cedar/inc/listen-http-compat.conf
  : > /etc/nginx/cedar/inc/listen-https-compat.conf
fi

exec "$@"
