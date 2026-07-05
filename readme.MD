#Git version Control notes

touch README.md
git init
git add README.md
git commit -m "first commit"
git remote add origin http://remote.git.repository/user/MemoryBridge.git
git push -u origin master

echo "# MemoryBridge" >> README.md
git init
git add README.md
git commit -m "first commit"
git branch -M main
git remote add origin https://github.com/arielroblesgonzalez-ctrl/MemoryBridge.git
git push -u origin main

#Slogan:
 Connecting memories, families and AI.

#Project Tree
MemoryBridge/
│ 
├── agent_core.py       # agent functions 
├── web_interface.py    # GUI server Flask 
│ 
├── templates/ 
| ├── control.html 
│ └── config.html 
├── static/
│ ├── styles.css 
│ └── background.jpg 
│ 
└── run_web.py          # execute all from wb
└── run_cli.py          # execute all from cli
  

#How to run



