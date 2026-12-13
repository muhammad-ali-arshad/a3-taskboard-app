// DevOps Assignment 3: deploy TaskBoard with Docker Compose, run the Selenium tests in a
// container (headless Chrome), and email the results to whoever made the push.
//
// Trigger: a push to this repository (GitHub webhook -> http://<EC2-IP>:8081/github-webhook/).
// The email address is read from the pushed commit (git log), never hard-coded.

pipeline {
    agent any

    triggers {
        githubPush()
    }

    options {
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '15'))
    }

    environment {
        COMPOSE_PROJECT_NAME = 'a3'                  // containers a3_web + a3_db, network a3_default
        APP_PORT     = '8090'                        // the app on the EC2: http://<EC2-IP>:8090
        TESTS_REPO   = 'https://github.com/muhammad-ali-arshad/a3-selenium-tests.git'
        TESTS_BRANCH = 'main'
        TEST_IMAGE   = 'a3-selenium-tests'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    // Who pushed: the author of the newest commit, taken from the commit itself.
                    env.PUSHER_EMAIL = sh(script: 'git log -1 --pretty=format:%ae', returnStdout: true).trim()
                    env.PUSHER_NAME  = sh(script: 'git log -1 --pretty=format:%an', returnStdout: true).trim()
                    env.COMMIT_ID    = sh(script: 'git log -1 --pretty=format:%h', returnStdout: true).trim()
                    env.COMMIT_MSG   = sh(script: 'git log -1 --pretty=format:%s', returnStdout: true).trim()
                    echo "Commit ${env.COMMIT_ID} by ${env.PUSHER_NAME} <${env.PUSHER_EMAIL}>: ${env.COMMIT_MSG}"
                }
            }
        }

        stage('Deploy') {
            steps {
                sh 'docker compose up -d --build'
                sh '''
                    for i in $(seq 1 40); do
                        if curl -fs "http://localhost:${APP_PORT}/health"; then
                            echo; echo "TaskBoard is up on port ${APP_PORT}"; exit 0
                        fi
                        sleep 3
                    done
                    echo "TaskBoard did not become healthy"; docker compose logs --tail=80; exit 1
                '''
            }
        }

        stage('Fetch tests') {
            steps {
                dir('selenium-tests') {
                    git url: env.TESTS_REPO, branch: env.TESTS_BRANCH
                }
            }
        }

        stage('Test') {
            steps {
                sh 'docker build -t "${TEST_IMAGE}" selenium-tests'
                script {
                    // The test container joins the app's network and opens http://web:5000.
                    // It runs as root (Chrome is happiest that way), so afterwards the results
                    // are handed back to the jenkins user.
                    def exitCode = sh(returnStatus: true, script: '''
                        set +e
                        docker run --rm -v "$WORKSPACE:/ws" --entrypoint rm "${TEST_IMAGE}" -rf /ws/test-results
                        mkdir -p test-results
                        docker run --rm \
                            --network "${COMPOSE_PROJECT_NAME}_default" \
                            --shm-size=1g \
                            -e BASE_URL=http://web:5000 \
                            -v "$WORKSPACE/test-results:/results" \
                            "${TEST_IMAGE}"
                        rc=$?
                        docker run --rm -v "$WORKSPACE/test-results:/results" --entrypoint chown "${TEST_IMAGE}" -R "$(id -u):$(id -g)" /results
                        exit $rc
                    ''')
                    def summary = junit(allowEmptyResults: true, testResults: 'test-results/results.xml')
                    env.TESTS_TOTAL   = "${summary?.totalCount ?: 0}"
                    env.TESTS_PASSED  = "${summary?.passCount ?: 0}"
                    env.TESTS_FAILED  = "${summary?.failCount ?: 0}"
                    env.TESTS_SKIPPED = "${summary?.skipCount ?: 0}"
                    echo "pytest exit code ${exitCode}: ${env.TESTS_PASSED}/${env.TESTS_TOTAL} passed, ${env.TESTS_FAILED} failed"
                    if (exitCode != 0 && env.TESTS_TOTAL == '0') {
                        error("The tests did not run (exit code ${exitCode})")
                    }
                }
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'test-results/*', allowEmptyArchive: true
            script {
                def to = env.PUSHER_EMAIL?.trim()
                if (!to) {
                    echo 'No email address in the commit, so no email was sent.'
                    return
                }
                emailext(
                    to: to,
                    subject: "TaskBoard build #${env.BUILD_NUMBER} ${currentBuild.currentResult}: ${env.TESTS_PASSED ?: 0}/${env.TESTS_TOTAL ?: 0} Selenium tests passed",
                    mimeType: 'text/html',
                    attachmentsPattern: 'test-results/report.html',
                    body: """
                        <h2>TaskBoard pipeline: ${currentBuild.currentResult}</h2>
                        <p>Hi ${env.PUSHER_NAME ?: 'there'}, your push started this Jenkins build.</p>
                        <table border="1" cellpadding="6" cellspacing="0">
                          <tr><td><b>Job</b></td><td>${env.JOB_NAME} #${env.BUILD_NUMBER}</td></tr>
                          <tr><td><b>Commit</b></td><td>${env.COMMIT_ID}: ${env.COMMIT_MSG}</td></tr>
                          <tr><td><b>Pushed by</b></td><td>${env.PUSHER_NAME} &lt;${to}&gt;</td></tr>
                          <tr><td><b>Tests run</b></td><td>${env.TESTS_TOTAL ?: 0}</td></tr>
                          <tr><td><b>Passed</b></td><td>${env.TESTS_PASSED ?: 0}</td></tr>
                          <tr><td><b>Failed</b></td><td>${env.TESTS_FAILED ?: 0}</td></tr>
                          <tr><td><b>Skipped</b></td><td>${env.TESTS_SKIPPED ?: 0}</td></tr>
                          <tr><td><b>App</b></td><td>port ${env.APP_PORT} on the EC2 instance</td></tr>
                        </table>
                        <p>The full test report is attached (report.html). Build log: ${env.BUILD_URL}console</p>
                    """
                )
                echo "Test results emailed to ${to}"
            }
        }
    }
}
